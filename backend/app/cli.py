"""Commandes d'administration, à lancer sur le serveur :

    docker compose exec api python -m app.cli create-admin --username proprietaire
    docker compose exec api python -m app.cli create-admin --username proprietaire --reset-password
    docker compose exec api python -m app.cli importer-comptes-rendus /chemin/fichier.json
    docker compose exec api python -m app.cli importer-depenses /chemin/reprise.json /chemin/justificatifs
    docker compose exec api python -m app.cli synchroniser-calendrier      (lancé chaque matin par cron)
    docker compose exec api python -m app.cli relancer-compte-rendu [--essai]   (cron quotidien)
    docker compose exec api python -m app.cli detecter-anomalies                (cron quotidien)
    docker compose exec api python -m app.cli envoyer-rapport-mensuel [--mois AAAA-MM] [--essai]  (cron le 15)

Le mot de passe est toujours saisi de façon masquée (getpass) : jamais en argument, donc jamais dans
l'historique du shell ni dans la liste des processus.
"""

import argparse
import getpass
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select, update

from app.core.db import get_engine
from app.core.security import hacher, probleme_mot_de_passe
from app.models import AppUser, UserSession
from app.services.audit import journaliser


def create_admin(username: str, reset_password: bool) -> int:
    from sqlalchemy.orm import Session

    username = username.strip().lower()
    with Session(get_engine()) as db:
        existant = db.scalar(select(AppUser).where(AppUser.username == username))
        if reset_password and existant is None:
            print(f"Aucun compte « {username} ».", file=sys.stderr)
            return 1
        if not reset_password and db.scalar(select(AppUser.id).limit(1)) is not None:
            print("Un compte administrateur existe déjà (application à utilisateur unique). "
                  "Utilisez --reset-password pour changer son mot de passe.", file=sys.stderr)
            return 1
        for _ in range(3):
            mot_de_passe = getpass.getpass("Mot de passe (12 caractères minimum) : ")
            if probleme := probleme_mot_de_passe(mot_de_passe, username):
                print(probleme, file=sys.stderr)
                continue
            if getpass.getpass("Confirmation : ") != mot_de_passe:
                print("Les deux saisies diffèrent.", file=sys.stderr)
                continue
            break
        else:
            return 1
        if existant:
            existant.password_hash = hacher(mot_de_passe)
            existant.is_active = True
            db.execute(update(UserSession).where(UserSession.user_id == existant.id,
                                                 UserSession.revoked_at.is_(None)).values(revoked_at=_maintenant()))
            journaliser(db, "mot_de_passe_reinitialise_cli", entite=existant)
            print(f"Mot de passe de « {username} » réinitialisé ; toutes ses sessions sont fermées.")
        else:
            user = AppUser(username=username, password_hash=hacher(mot_de_passe))
            db.add(user)
            db.flush()
            journaliser(db, "compte_cree_cli", entite=user)
            print(f"Compte « {username} » créé.")
        db.commit()
    return 0


def _maintenant() -> datetime:
    return datetime.now(UTC)


def importer_comptes_rendus(chemin: str) -> int:
    from sqlalchemy.orm import Session

    from app.services.comptes_rendus import importer_historique

    with Session(get_engine()) as db:
        resultat = importer_historique(db, Path(chemin).read_text("utf-8"))
        db.commit()
    for ligne in resultat:
        print(ligne)
    return 0


def importer_depenses(chemin: str, dossier: str) -> int:
    from sqlalchemy.orm import Session

    from app.services.reprise import importer_depenses as importer

    with Session(get_engine()) as db:
        resultat = importer(db, Path(chemin).read_text("utf-8"), Path(dossier))
        db.commit()  # tout ou rien : une erreur sur une ligne annule l'ensemble
    for ligne in resultat:
        print(ligne)
    return 0


def synchroniser_calendrier() -> int:
    from sqlalchemy.orm import Session

    from app.services.calendrier import LienInvalide, synchroniser

    with Session(get_engine()) as db:
        try:
            synchro = synchroniser(db, origine="automatique")
        except LienInvalide as erreur:
            print(f"Synchronisation non lancée : {erreur}")
            return 0
        db.commit()
    print(f"{datetime.now(UTC):%Y-%m-%d %H:%M} {synchro.status} : {synchro.message}")
    return 0 if synchro.status == "ok" else 1


def relancer_compte_rendu(essai: bool) -> int:
    from sqlalchemy.orm import Session

    from app.services.relances import executer

    with Session(get_engine()) as db:
        resultat = executer(db, essai=essai)
        if not essai:
            db.commit()
    print(f"{datetime.now(UTC):%Y-%m-%d %H:%M} {resultat}")
    return 1 if "erreur" in resultat.split("\n")[0] else 0


def detecter_anomalies() -> int:
    from sqlalchemy.orm import Session

    from app.services.anomalies import detecter

    with Session(get_engine()) as db:
        bilan = detecter(db)
        db.commit()
    print(f"{datetime.now(UTC):%Y-%m-%d %H:%M} anomalies : {bilan}")
    return 0


def envoyer_rapport_mensuel(mois: str | None, essai: bool) -> int:
    from datetime import date

    from sqlalchemy.orm import Session

    from app.services import rapports

    annee, numero = (int(mois[:4]), int(mois[5:7])) if mois else rapports.mois_precedent(date.today())
    with Session(get_engine()) as db:
        print(f"{datetime.now(UTC):%Y-%m-%d %H:%M} {rapports.envoyer(db, annee, numero, essai=essai)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commandes = parser.add_subparsers(dest="commande", required=True)
    admin = commandes.add_parser("create-admin", help="créer le compte (ou réinitialiser son mot de passe)")
    admin.add_argument("--username", required=True)
    admin.add_argument("--reset-password", action="store_true")
    imp = commandes.add_parser("importer-comptes-rendus", help="reprendre l'historique des comptes rendus (JSON)")
    imp.add_argument("chemin")
    dep = commandes.add_parser("importer-depenses", help="reprendre un lot de dépenses avec justificatifs (JSON)")
    dep.add_argument("chemin")
    dep.add_argument("dossier", help="dossier contenant les justificatifs cités dans le JSON")
    commandes.add_parser("synchroniser-calendrier", help="lire le calendrier Airbnb (export iCal)")
    commandes.add_parser("detecter-anomalies", help="mettre à jour le registre des anomalies")
    rap = commandes.add_parser("envoyer-rapport-mensuel", help="envoyer le rapport du mois au propriétaire")
    rap.add_argument("--mois", help="AAAA-MM (par défaut : mois précédent)")
    rap.add_argument("--essai", action="store_true")
    rel = commandes.add_parser("relancer-compte-rendu", help="relancer la conciergerie si le délai est dépassé")
    rel.add_argument("--essai", action="store_true", help="affiche le message sans rien envoyer")
    args = parser.parse_args(argv)
    if args.commande == "create-admin":
        return create_admin(args.username, args.reset_password)
    if args.commande == "detecter-anomalies":
        return detecter_anomalies()
    if args.commande == "envoyer-rapport-mensuel":
        return envoyer_rapport_mensuel(args.mois, args.essai)
    if args.commande == "relancer-compte-rendu":
        return relancer_compte_rendu(args.essai)
    if args.commande == "synchroniser-calendrier":
        return synchroniser_calendrier()
    if args.commande == "importer-depenses":
        return importer_depenses(args.chemin, args.dossier)
    return importer_comptes_rendus(args.chemin)


if __name__ == "__main__":
    sys.exit(main())

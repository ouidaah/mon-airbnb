"""Commandes d'administration, à lancer sur le serveur :

    docker compose exec api python -m app.cli create-admin --username proprietaire
    docker compose exec api python -m app.cli create-admin --username proprietaire --reset-password
    docker compose exec api python -m app.cli creer-lecteur --username cabinet-x --expire 2027-01-31 [--organisation X]
    docker compose exec api python -m app.cli prolonger-lecteur --username cabinet-x --expire 2027-04-30
    docker compose exec api python -m app.cli revoquer-lecteur --username cabinet-x
    docker compose exec api python -m app.cli lister-comptes
    docker compose exec api python -m app.cli verifier-justificatifs [--corbeille]
    docker compose exec -T api python -m app.cli importer-comptes-rendus - [--mettre-a-jour] < fichier.json
    docker compose exec api python -m app.cli importer-depenses /chemin/reprise.json /chemin/justificatifs
    docker compose exec api python -m app.cli synchroniser-calendrier      (lancé chaque matin par cron)
    docker compose exec api python -m app.cli relancer-compte-rendu [--essai]   (cron quotidien)
    docker compose exec api python -m app.cli detecter-anomalies                (cron quotidien)
    docker compose exec api python -m app.cli envoyer-rapport-mensuel [--mois AAAA-MM] [--essai]  (cron le 15)
    docker compose exec api python -m app.cli relever-internet                  (cron quotidien)
    docker compose exec api python -m app.cli rappeler-captures [--essai]       (cron le 1er et le 15)
    docker compose exec -T api python -m app.cli signaler-tache sauvegarde ok|erreur "message"  (backup.sh)

Chaque tâche planifiée est inscrite au journal des tâches (page Santé) ; un échec est notifié au propriétaire.

Le mot de passe est toujours saisi de façon masquée (getpass) : jamais en argument, donc jamais dans
l'historique du shell ni dans la liste des processus.
"""

import argparse
import getpass
import sys
from datetime import UTC, date, datetime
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
        if reset_password and (existant is None or existant.lecteur):
            print(f"Aucun compte propriétaire « {username} ».", file=sys.stderr)
            return 1
        if not reset_password and db.scalar(select(AppUser.id).where(AppUser.role == "proprietaire").limit(1)):
            print("Un compte administrateur existe déjà (application à utilisateur unique). "
                  "Utilisez --reset-password pour changer son mot de passe.", file=sys.stderr)
            return 1
        mot_de_passe = _saisir_mot_de_passe(username)
        if mot_de_passe is None:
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


def _saisir_mot_de_passe(username: str) -> str | None:
    for _ in range(3):
        mot_de_passe = getpass.getpass("Mot de passe (12 caractères minimum) : ")
        if probleme := probleme_mot_de_passe(mot_de_passe, username):
            print(probleme, file=sys.stderr)
            continue
        if getpass.getpass("Confirmation : ") != mot_de_passe:
            print("Les deux saisies diffèrent.", file=sys.stderr)
            continue
        return mot_de_passe
    return None


def _maintenant() -> datetime:
    return datetime.now(UTC)


def _date(texte: str) -> date | None:
    try:
        return date.fromisoformat(texte)
    except ValueError:
        print("Date attendue au format AAAA-MM-JJ (dernier jour d'accès).", file=sys.stderr)
        return None


def creer_lecteur(username: str, expire: str, organisation: str | None) -> int:
    """Compte en lecture seule (cabinet d'audit ou comptable). Aussi possible depuis l'écran « Accès du cabinet »."""
    from sqlalchemy.orm import Session

    from app.services import comptes

    dernier = _date(expire)
    if dernier is None:
        return 1
    with Session(get_engine()) as db:
        try:
            comptes.fin_d_acces(dernier)
            if db.scalar(select(AppUser.id).where(AppUser.username == username.strip().lower())):
                raise comptes.CompteRefuse(f"Le compte « {username.strip().lower()} » existe déjà.")
            mot_de_passe = _saisir_mot_de_passe(username.strip().lower())
            if mot_de_passe is None:
                return 1
            nom = comptes.creer_lecteur(db, username, mot_de_passe, dernier, organisation).username
        except comptes.CompteRefuse as refus:
            print(refus, file=sys.stderr)
            return 1
        db.commit()
    print(f"Compte lecteur « {nom} » créé, valable jusqu'au {dernier:%d/%m/%Y} inclus.")
    return 0


def prolonger_lecteur(username: str, expire: str) -> int:
    from sqlalchemy.orm import Session

    from app.services import comptes

    dernier = _date(expire)
    if dernier is None:
        return 1
    with Session(get_engine()) as db:
        user = comptes.lecteur(db, username=username)
        if user is None:
            print(f"Aucun compte lecteur « {username} ».", file=sys.stderr)
            return 1
        try:
            comptes.prolonger(db, user, dernier)
        except comptes.CompteRefuse as refus:
            print(refus, file=sys.stderr)
            return 1
        db.commit()
    print(f"Accès de « {username} » valable jusqu'au {dernier:%d/%m/%Y} inclus.")
    return 0


def revoquer_lecteur(username: str) -> int:
    from sqlalchemy.orm import Session

    from app.services import comptes

    with Session(get_engine()) as db:
        user = comptes.lecteur(db, username=username)
        if user is None:
            print(f"Aucun compte lecteur « {username} ».", file=sys.stderr)
            return 1
        comptes.revoquer(db, user)
        db.commit()
    print(f"Accès de « {username} » révoqué ; ses sessions sont fermées.")
    return 0


def lister_comptes() -> int:
    from sqlalchemy.orm import Session

    from app.services import comptes

    with Session(get_engine()) as db:
        for u in db.scalars(select(AppUser).order_by(AppUser.id)):
            details = [u.role + (f" ({u.organisation})" if u.organisation else ""),
                       "actif" if comptes.actif(u) else "inactif"]
            if u.expires_at:
                details.append(f"jusqu'au {comptes.dernier_jour(u):%d/%m/%Y}")
            if u.last_login_at:
                details.append(f"dernière connexion {u.last_login_at.astimezone(comptes.COTONOU):%d/%m/%Y %H:%M}")
            print(f"{u.username} — {', '.join(details)}")
    return 0


def verifier_justificatifs(corbeille: bool) -> int:
    """Fichiers orphelins (aucun justificatif ne les référence) et fichiers manquants (après une restauration)."""
    import shutil

    from sqlalchemy.orm import Session

    from app.core.config import get_settings
    from app.services.documents import controler_stockage

    with Session(get_engine()) as db:
        orphelins, manquants = controler_stockage(db)
    racine = Path(get_settings().documents_dir)
    for f in orphelins:
        print(f"orphelin : {f.relative_to(racine).as_posix()}")
        if corbeille:  # jamais d'effacement : déplacés dans documents/corbeille, à vider à la main
            cible = racine / "corbeille" / f.relative_to(racine)
            cible.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(f, cible)
    for cle in manquants:
        print(f"MANQUANT : {cle}")
    print(f"{len(orphelins)} orphelin(s){' déplacé(s) dans documents/corbeille' if corbeille and orphelins else ''}, "
          f"{len(manquants)} manquant(s).")
    return 1 if manquants else 0


def importer_comptes_rendus(chemin: str, mettre_a_jour: bool = False) -> int:
    from sqlalchemy.orm import Session

    from app.services.comptes_rendus import importer_historique

    contenu = sys.stdin.read() if chemin == "-" else Path(chemin).read_text("utf-8")  # « - » : entrée standard
    with Session(get_engine()) as db:
        try:
            resultat = importer_historique(db, contenu, mettre_a_jour)
        except ValueError as erreur:
            print(erreur, file=sys.stderr)
            return 1
        db.commit()  # tout ou rien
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


def _journaliser_tache(tache: str, statut: str, message: str, debut: datetime, details: dict | None = None) -> None:
    """Inscrit l'exécution au journal (session séparée : un échec de la tâche n'empêche pas son inscription)."""
    from sqlalchemy.orm import Session

    from app.services.taches import enregistrer

    with Session(get_engine()) as db:
        enregistrer(db, tache, statut, message, details=details, debut=debut)
        db.commit()


def _executer_tache(tache: str, fonction) -> int:
    """Exécute fonction() → (statut, message, details), la journalise, et convertit toute exception en échec."""
    debut = _maintenant()
    try:
        statut, message, details = fonction()
    except Exception as erreur:  # noqa: BLE001 - l'échec est journalisé et notifié, puis signalé à cron
        statut, message, details = "erreur", f"{type(erreur).__name__} : {str(erreur)[:500]}", None
    print(f"{_maintenant():%Y-%m-%d %H:%M} {tache} {statut} : {message}")
    _journaliser_tache(tache, statut, message, debut, details)
    return 0 if statut == "ok" else 1


def synchroniser_calendrier() -> int:
    from sqlalchemy.orm import Session

    from app.services.calendrier import LienInvalide, synchroniser

    def tache():
        with Session(get_engine()) as db:
            try:
                synchro = synchroniser(db, origine="automatique")
            except LienInvalide as erreur:
                return "ok", f"synchronisation non lancée : {erreur}", None
            statut, message = synchro.status, synchro.message or synchro.status  # lus avant la fermeture de session
            db.commit()
        return ("ok" if statut == "ok" else "erreur"), message, None

    return _executer_tache("calendrier", tache)


def relever_internet() -> int:
    from sqlalchemy.orm import Session

    from app.services.internet import ReleveImpossible, relever

    def tache():
        with Session(get_engine()) as db:
            try:
                bilan = relever(db)
            except ReleveImpossible as erreur:
                return "erreur", f"relevé impossible : {erreur}", None
            db.commit()
        return "ok", (f"{bilan['nouveaux']} nouveau(x) rechargement(s), {bilan['total']} au total "
                      f"({bilan['messages']} message(s) lus)"), bilan

    return _executer_tache("internet", tache)


def relancer_compte_rendu(essai: bool) -> int:
    from sqlalchemy.orm import Session

    from app.services.relances import executer

    if essai:
        with Session(get_engine()) as db:
            print(executer(db, essai=True))
        return 0

    def tache():
        with Session(get_engine()) as db:
            resultat = executer(db)
            db.commit()
        return ("erreur" if "erreur" in resultat.split("\n")[0] else "ok"), resultat, None

    return _executer_tache("relance", tache)


def detecter_anomalies() -> int:
    from sqlalchemy.orm import Session

    from app.services.anomalies import detecter
    from app.services.taches import notifier_anomalies, verifier_retards

    def tache():
        with Session(get_engine()) as db:
            bilan = detecter(db)
            db.commit()
            retards = verifier_retards(db)  # contrôle quotidien des autres tâches (sauvegarde comprise)
        notification = "; ".join(x for x in (notifier_anomalies(bilan["nouvelles_importantes"]), retards) if x)
        message = (f"{bilan['detectees']} point(s) détecté(s), {bilan['nouvelles']} nouveau(x), "
                   f"{bilan['rouvertes']} rouvert(s), {bilan['resolues']} résolu(s)")
        return "ok", message + (f" ; {notification}" if notification else ""), bilan

    return _executer_tache("anomalies", tache)


def envoyer_rapport_mensuel(mois: str | None, essai: bool) -> int:
    from datetime import date

    from sqlalchemy.orm import Session

    from app.services import rapports

    annee, numero = (int(mois[:4]), int(mois[5:7])) if mois else rapports.mois_precedent(date.today())
    if essai:
        with Session(get_engine()) as db:
            print(rapports.envoyer(db, annee, numero, essai=True))
        return 0

    def tache():
        with Session(get_engine()) as db:
            resultat = rapports.envoyer(db, annee, numero)
        return ("erreur" if "non envoyé" in resultat else "ok"), resultat, None

    return _executer_tache("rapport", tache)


def rappeler_captures(essai: bool) -> int:
    from datetime import date

    from app.services.presence import rappel
    from app.services.taches import notifier

    contenu = rappel(date.today())
    if contenu is None:
        print("Pas de rappel aujourd'hui (rappels le 1er et le 15).")
        return 0
    if essai:
        print(f"[ESSAI] {contenu[0]}\n\n{contenu[1]}")
        return 0

    def tache():
        resultat = notifier(*contenu)
        return ("ok" if resultat == "notification envoyée" else "erreur"), f"{contenu[0]} : {resultat}", None

    return _executer_tache("rappel_presence", tache)


def signaler_tache(tache: str, statut: str, message: str) -> int:
    """Pour les tâches lancées hors de l'application (sauvegarde) : inscription au journal et notification."""
    _journaliser_tache(tache, statut, message, _maintenant())
    print(f"{_maintenant():%Y-%m-%d %H:%M} {tache} {statut} : {message}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commandes = parser.add_subparsers(dest="commande", required=True)
    admin = commandes.add_parser("create-admin", help="créer le compte (ou réinitialiser son mot de passe)")
    admin.add_argument("--username", required=True)
    admin.add_argument("--reset-password", action="store_true")
    lec = commandes.add_parser("creer-lecteur", help="compte en lecture seule pour un cabinet (expiration + TOTP)")
    lec.add_argument("--username", required=True)
    lec.add_argument("--expire", required=True, help="dernier jour d'accès, AAAA-MM-JJ")
    lec.add_argument("--organisation")
    pro = commandes.add_parser("prolonger-lecteur", help="changer la date d'expiration d'un lecteur")
    pro.add_argument("--username", required=True)
    pro.add_argument("--expire", required=True, help="dernier jour d'accès, AAAA-MM-JJ")
    rev = commandes.add_parser("revoquer-lecteur", help="désactiver un lecteur et fermer ses sessions")
    rev.add_argument("--username", required=True)
    commandes.add_parser("lister-comptes", help="comptes, rôles et dates d'expiration")
    ver = commandes.add_parser("verifier-justificatifs", help="fichiers orphelins ou manquants du stockage")
    ver.add_argument("--corbeille", action="store_true", help="déplacer les orphelins dans documents/corbeille")
    imp = commandes.add_parser("importer-comptes-rendus", help="reprendre l'historique des comptes rendus (JSON)")
    imp.add_argument("chemin", help="fichier JSON, ou « - » pour l'entrée standard")
    imp.add_argument("--mettre-a-jour", action="store_true",
                     help="appliquer la nouvelle version (période, cumuls) des comptes rendus déjà présents")
    dep = commandes.add_parser("importer-depenses", help="reprendre un lot de dépenses avec justificatifs (JSON)")
    dep.add_argument("chemin")
    dep.add_argument("dossier", help="dossier contenant les justificatifs cités dans le JSON")
    commandes.add_parser("synchroniser-calendrier", help="lire le calendrier Airbnb (export iCal)")
    commandes.add_parser("detecter-anomalies", help="mettre à jour le registre des anomalies")
    rap_cap = commandes.add_parser("rappeler-captures", help="rappel des captures de la caméra (le 1er et le 15)")
    rap_cap.add_argument("--essai", action="store_true")
    commandes.add_parser("relever-internet", help="relever les rechargements Isocel dans la messagerie (lecture seule)")
    sig = commandes.add_parser("signaler-tache", help="inscrire le résultat d'une tâche externe (sauvegarde)")
    sig.add_argument("tache", choices=["sauvegarde"])
    sig.add_argument("statut", choices=["ok", "erreur"])
    sig.add_argument("message")
    rap = commandes.add_parser("envoyer-rapport-mensuel", help="envoyer le rapport du mois au propriétaire")
    rap.add_argument("--mois", help="AAAA-MM (par défaut : mois précédent)")
    rap.add_argument("--essai", action="store_true")
    rel = commandes.add_parser("relancer-compte-rendu", help="relancer la conciergerie si le délai est dépassé")
    rel.add_argument("--essai", action="store_true", help="affiche le message sans rien envoyer")
    args = parser.parse_args(argv)
    if args.commande == "create-admin":
        return create_admin(args.username, args.reset_password)
    if args.commande == "creer-lecteur":
        return creer_lecteur(args.username, args.expire, args.organisation)
    if args.commande == "prolonger-lecteur":
        return prolonger_lecteur(args.username, args.expire)
    if args.commande == "revoquer-lecteur":
        return revoquer_lecteur(args.username)
    if args.commande == "lister-comptes":
        return lister_comptes()
    if args.commande == "verifier-justificatifs":
        return verifier_justificatifs(args.corbeille)
    if args.commande == "detecter-anomalies":
        return detecter_anomalies()
    if args.commande == "rappeler-captures":
        return rappeler_captures(args.essai)
    if args.commande == "relever-internet":
        return relever_internet()
    if args.commande == "signaler-tache":
        return signaler_tache(args.tache, args.statut, args.message)
    if args.commande == "envoyer-rapport-mensuel":
        return envoyer_rapport_mensuel(args.mois, args.essai)
    if args.commande == "relancer-compte-rendu":
        return relancer_compte_rendu(args.essai)
    if args.commande == "synchroniser-calendrier":
        return synchroniser_calendrier()
    if args.commande == "importer-depenses":
        return importer_depenses(args.chemin, args.dossier)
    return importer_comptes_rendus(args.chemin, args.mettre_a_jour)


if __name__ == "__main__":
    sys.exit(main())

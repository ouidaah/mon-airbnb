"""Calendrier : lien iCal Airbnb (secret chiffré), synchronisation, vue mensuelle, recoupement (Sprint 3).

Pas de scraping ni de connexion au compte Airbnb : seul l'export iCal officiel est lu, en lecture seule.
"""

import base64
import hashlib
import logging
import re
import urllib.request
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.domain.calendrier import EvenementAirbnb, FluxInvalide, SejourDeclare, lire_ical, recouper
from app.models import AirbnbCalendarEvent, CalendarBlock, CalendarSync, Reservation
from app.services.audit import journaliser
from app.services.comptes_rendus import logement

HOTE_AIRBNB = re.compile(r"(^|\.)airbnb\.[a-z]{2,3}(\.[a-z]{2})?$")
TAILLE_MAX = 2 * 1024 * 1024
logger = logging.getLogger("monairbnb")


class LienInvalide(ValueError):
    pass


# --- Secret ------------------------------------------------------------------------------------

def _fernet() -> Fernet:
    cle = hashlib.sha256(f"monairbnb-ical:{get_settings().secret_key}".encode()).digest()
    return Fernet(base64.urlsafe_b64encode(cle))


def chiffrer(texte: str) -> str:
    return _fernet().encrypt(texte.encode()).decode()


def dechiffrer(jeton: str) -> str:
    try:
        return _fernet().decrypt(jeton.encode()).decode()
    except InvalidToken:
        raise LienInvalide("Lien enregistré illisible (clé de l'application changée) : "
                           "saisissez-le à nouveau.") from None


def valider_lien(url: str) -> str:
    """N'accepte qu'un export iCal Airbnb en HTTPS (empêche d'utiliser le serveur pour joindre d'autres adresses)."""
    url = url.strip()
    morceaux = urlparse(url)
    if morceaux.scheme != "https" or not morceaux.hostname or not HOTE_AIRBNB.search(morceaux.hostname):
        raise LienInvalide("Le lien doit être un lien https d'Airbnb (Calendrier → Exporter le calendrier).")
    if "/calendar/ical/" not in morceaux.path:
        raise LienInvalide("Ce lien Airbnb n'est pas un export de calendrier (il doit contenir /calendar/ical/).")
    return url


def masquer(url: str) -> str:
    morceaux = urlparse(url)
    identifiant = morceaux.path.rsplit("/", 1)[-1].split(".")[0]
    return f"https://{morceaux.hostname}/calendar/ical/{identifiant[:4]}…"


# --- Synchronisation ---------------------------------------------------------------------------

def telecharger(url: str) -> str:
    url = valider_lien(url)  # revalidé ici : seul un lien https d'Airbnb peut être ouvert
    requete = urllib.request.Request(url, headers={"User-Agent": "MonAirbnb/1.0 (export iCal)"})  # noqa: S310
    with urllib.request.urlopen(requete, timeout=20) as reponse:  # noqa: S310
        contenu = reponse.read(TAILLE_MAX + 1)
    if len(contenu) > TAILLE_MAX:
        raise FluxInvalide("Calendrier trop volumineux.")
    return contenu.decode("utf-8", errors="replace")


def synchroniser_en_arriere_plan(origine: str) -> None:
    """Lancée par les routes après leur réponse : l'écran n'attend pas Airbnb (jusqu'à 20 s).

    Le téléchargement se fait hors de toute transaction : la première session ne sert qu'à lire le lien chiffré et
    se ferme avant l'appel réseau ; la seconde, courte, applique le résultat. Exécutée dans le pool de threads du
    worker, elle ne bloque pas le traitement des autres requêtes. Le résultat est inscrit dans calendar_sync.
    """
    from app.core.db import get_engine

    with Session(get_engine()) as db:
        lien_chiffre = logement(db).ical_url_chiffre
    if not lien_chiffre:
        return
    contenu, erreur = None, None
    try:
        contenu = telecharger(valider_lien(dechiffrer(lien_chiffre)))
    except Exception as e:  # noqa: BLE001 - transmise à synchroniser(), qui l'inscrit dans l'historique
        erreur = e

    def deja_telecharge(_url: str) -> str:
        if erreur is not None:
            raise erreur
        return contenu

    try:
        with Session(get_engine()) as db:
            synchroniser(db, origine, lecteur=deja_telecharge)
            db.commit()
    except Exception:  # noqa: BLE001 - après la réponse : personne pour recevoir l'erreur, elle est journalisée
        logger.exception("Synchronisation du calendrier en arrière-plan impossible")


def synchroniser(db: Session, origine: str = "manuel", lecteur: Callable[[str], str] | None = None) -> CalendarSync:
    """Lit le calendrier Airbnb et met à jour les événements. En cas d'échec, rien n'est modifié ni effacé."""
    lecteur = lecteur or telecharger
    bien = logement(db)
    maintenant = datetime.now(UTC)
    if not bien.ical_url_chiffre:
        raise LienInvalide("Aucun lien de calendrier Airbnb enregistré.")
    try:
        evenements = lire_ical(lecteur(valider_lien(dechiffrer(bien.ical_url_chiffre))))
    except (LienInvalide, FluxInvalide) as erreur:
        message = str(erreur)
    except Exception as erreur:  # réseau, HTTP… : message générique, jamais le lien lui-même
        message = f"Calendrier Airbnb injoignable ({type(erreur).__name__}). Les données précédentes sont conservées."
    else:
        message = None
    if message:
        synchro = CalendarSync(property_id=bien.id, status="erreur", message=message, origin=origine)
        db.add(synchro)
        db.flush()
        return synchro

    existants = {e.uid: e for e in db.scalars(select(AirbnbCalendarEvent).where(
        AirbnbCalendarEvent.property_id == bien.id))}
    ajoutes = modifies = retires = 0
    vus = set()
    for ev in evenements:
        vus.add(ev.uid)
        actuel = existants.get(ev.uid)
        if actuel is None:
            db.add(AirbnbCalendarEvent(property_id=bien.id, uid=ev.uid, kind=ev.kind, start_date=ev.debut,
                                       end_date=ev.fin, confirmation_code=ev.code))
            ajoutes += 1
            continue
        valeurs = (ev.kind, ev.debut, ev.fin, ev.code)
        if (actuel.kind, actuel.start_date, actuel.end_date, actuel.confirmation_code) != valeurs \
                or actuel.removed_at is not None:
            actuel.kind, actuel.start_date, actuel.end_date, actuel.confirmation_code = valeurs
            actuel.removed_at = None
            modifies += 1
        actuel.last_seen_at = maintenant
    aujourd_hui = maintenant.date()
    for uid, actuel in existants.items():
        # Disparu du flux : annulé s'il était à venir ; un événement passé peut simplement sortir de l'export
        if uid not in vus and actuel.removed_at is None and actuel.end_date > aujourd_hui:
            actuel.removed_at = maintenant
            retires += 1
    synchro = CalendarSync(property_id=bien.id, status="ok", events_total=len(evenements), added=ajoutes,
                           updated=modifies, removed=retires, origin=origine,
                           message=f"{len(evenements)} événement(s) lus : {ajoutes} nouveau(x), {modifies} modifié(s), "
                                   f"{retires} retiré(s).")
    db.add(synchro)
    db.flush()
    journaliser(db, "calendrier_synchronise", entite=synchro,
                apres={"evenements": len(evenements), "ajoutes": ajoutes, "modifies": modifies, "retires": retires})
    return synchro


# --- Recoupement et vue mensuelle ----------------------------------------------------------------

def _donnees(db: Session):
    bien = logement(db)
    sejours = [SejourDeclare(r.id, r.source, r.check_in, r.check_out, r.guest_label or "sans nom")
               for r in db.scalars(select(Reservation).where(Reservation.property_id == bien.id,
                                                             Reservation.status != "annulee"))]
    evenements = list(db.scalars(select(AirbnbCalendarEvent).where(
        AirbnbCalendarEvent.property_id == bien.id, AirbnbCalendarEvent.removed_at.is_(None))))
    blocages = list(db.scalars(select(CalendarBlock).where(CalendarBlock.property_id == bien.id)
                               .order_by(CalendarBlock.start_date)))
    return bien, sejours, evenements, blocages


def fenetre_observee(bien, evenements) -> tuple[date, date] | None:
    """Période sur laquelle le calendrier Airbnb renseigne : du premier au dernier événement lu."""
    if not evenements:
        return None
    debut = min(e.start_date for e in evenements)
    if bien.commercial_start:
        debut = max(debut, bien.commercial_start)
    return debut, max(e.end_date for e in evenements)


def ecarts(db: Session) -> dict:
    bien, sejours, evenements, blocages = _donnees(db)
    fenetre = fenetre_observee(bien, evenements)
    if fenetre is None:
        return {"fenetre": None, "ecarts": []}
    liste = recouper(sejours, [EvenementAirbnb(e.uid, e.kind, e.start_date, e.end_date, e.confirmation_code)
                               for e in evenements],
                     [(b.start_date, b.end_date) for b in blocages], fenetre)
    return {"fenetre": {"debut": fenetre[0].isoformat(), "fin": fenetre[1].isoformat()},
            "ecarts": [{"type": e.type, "debut": e.debut.isoformat(), "fin": e.fin.isoformat(), "nuits": e.nuits,
                        "message": e.message, "reservation_id": e.sejour_id} for e in liste]}


def mois(db: Session, annee: int, numero: int, avec_presence: bool = True) -> dict:
    bien, sejours, evenements, blocages = _donnees(db)
    premier = date(annee, numero, 1)
    lendemain = date(annee + (numero == 12), numero % 12 + 1, 1)
    synthese = ecarts(db)
    from app.services.presence import observations

    presence = observations(db) if avec_presence else {}  # masquée aux lecteurs (D29)
    jours = []
    jour = premier
    while jour < lendemain:
        sejour = next((s for s in sejours if s.debut <= jour < s.fin), None)
        airbnb = next((e for e in evenements if e.start_date <= jour < e.end_date), None)
        blocage = next((b for b in blocages if b.start_date <= jour < b.end_date), None)
        types_ecart = sorted({e["type"] for e in synthese["ecarts"]
                              if e["debut"] <= jour.isoformat() < e["fin"]})
        jours.append({
            "date": jour.isoformat(),
            "sejour": sejour and {"id": sejour.id, "source": sejour.source, "libelle": sejour.libelle,
                                  "arrivee": sejour.debut == jour,
                                  "depart_lendemain": sejour.fin == jour + timedelta(days=1)},
            "airbnb": airbnb and {"kind": airbnb.kind, "code": airbnb.confirmation_code},
            "blocage": blocage and {"id": blocage.id, "reason": blocage.reason},
            "ecarts": types_ecart,
            "presence": presence.get(jour),  # True détecté, False observé sans détection, None non couvert
        })
        jour += timedelta(days=1)
    return {"mois": f"{annee}-{numero:02d}", "jours": jours, "fenetre": synthese["fenetre"],
            "ecarts_du_mois": [e for e in synthese["ecarts"]
                               if e["debut"] < lendemain.isoformat() and e["fin"] > premier.isoformat()]}

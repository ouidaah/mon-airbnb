"""Présence (Sprint 7) : captures du calendrier de la caméra, jours observés, périodes et rapprochement.

Solution d'attente avant la serrure Nuki : les jours sont cochés à la main par le propriétaire à côté de sa capture
(pas de lecture automatique de l'image). Le moteur ne dépend pas de la source : la Nuki écrira dans la même table.
"""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.presence import Sejour, periodes, presences_sans_sejour, sejours_sans_detection
from app.models import CalendarBlock, PresenceCapture, PresenceDay, Reservation
from app.services import documents
from app.services.audit import journaliser
from app.services.comptes_rendus import logement

RECUL_JOURS = 30  # profondeur constatée du calendrier Tapo (le 23/10/2026, premier jour visible : 24/09)
MOTIFS_EXPLICATIFS = ("usage_proprietaire", "travaux")  # D22


class CaptureRefusee(ValueError):
    pass


def _fin_mois(premier: date) -> date:
    return date(premier.year + (premier.month == 12), premier.month % 12 + 1, 1) - timedelta(days=1)


def couverture_par_defaut(mois: date, pris_le: date) -> tuple[date, date] | None:
    """Jours qu'une capture peut montrer : les 30 jours précédant la capture, limités au mois affiché."""
    debut = max(mois, pris_le - timedelta(days=RECUL_JOURS - 1))
    fin = min(_fin_mois(mois), pris_le - timedelta(days=1))
    return (debut, fin) if debut <= fin else None


# --- Données -----------------------------------------------------------------------------------------------

def observations(db: Session) -> dict[date, bool]:
    """Toutes sources confondues : un jour est détecté si une source au moins l'a détecté."""
    resultat: dict[date, bool] = {}
    for j in db.scalars(select(PresenceDay).where(PresenceDay.property_id == logement(db).id)):
        resultat[j.day] = resultat.get(j.day, False) or j.detected
    return resultat


def sejours(db: Session) -> list[Sejour]:
    return [Sejour(r.id, r.check_in, r.check_out, r.guest_label or r.source)
            for r in db.scalars(select(Reservation).where(Reservation.property_id == logement(db).id,
                                                          Reservation.status != "annulee")
                                .order_by(Reservation.check_in))]


def blocages_explicatifs(db: Session) -> list[tuple[date, date]]:
    return [(b.start_date, b.end_date) for b in db.scalars(select(CalendarBlock).where(
        CalendarBlock.property_id == logement(db).id, CalendarBlock.reason.in_(MOTIFS_EXPLICATIFS)))]


def synthese(db: Session) -> dict:
    observes = observations(db)
    liste_sejours = sejours(db)
    blocages = blocages_explicatifs(db)
    detectes = {j for j, d in observes.items() if d}
    sans_sejour = presences_sans_sejour(observes, liste_sejours, blocages)
    sans_detection = sejours_sans_detection(observes, liste_sejours)
    return {
        "couverture": {"premier": min(observes).isoformat(), "dernier": max(observes).isoformat(),
                       "jours_observes": len(observes), "jours_detectes": len(detectes)} if observes else None,
        "periodes": [{"debut": p.debut.isoformat(), "fin": p.fin.isoformat(), "duree": p.duree, "nature": p.nature,
                      "jours_detectes": p.jours_detectes,
                      "sans_sejour": any(q.debut >= p.debut and q.fin <= p.fin for q in sans_sejour)}
                     for p in periodes(detectes, observes)],
        "presences_sans_sejour": [{"debut": p.debut.isoformat(), "fin": p.fin.isoformat(), "duree": p.duree,
                                   "nature": p.nature} for p in sans_sejour],
        "sejours_sans_detection": [{"reservation_id": s.id, "arrivee": s.debut.isoformat(),
                                    "depart": s.fin.isoformat(), "libelle": s.libelle} for s in sans_detection],
    }


def mois(db: Session, premier: date) -> dict:
    observes = observations(db)
    fin = _fin_mois(premier)
    jours = []
    jour = premier
    while jour <= fin:
        etat = observes.get(jour)
        jours.append({"date": jour.isoformat(),
                      "etat": "non_couvert" if etat is None else "detecte" if etat else "non_detecte"})
        jour += timedelta(days=1)
    captures = db.scalars(select(PresenceCapture).where(PresenceCapture.month == premier)
                          .order_by(PresenceCapture.taken_on.desc(), PresenceCapture.id.desc()))
    return {"mois": f"{premier:%Y-%m}", "jours": jours,
            "captures": [capture_out(c, jours_detectes(db, c)) for c in captures]}


def capture_out(c: PresenceCapture, jours: list[str]) -> dict:
    return {"id": c.id, "mois": f"{c.month:%Y-%m}", "pris_le": c.taken_on.isoformat(), "document_id": c.document_id,
            "couvert_du": c.covered_from.isoformat() if c.covered_from else None,
            "couvert_au": c.covered_to.isoformat() if c.covered_to else None,
            "valide_le": c.validated_at.isoformat() if c.validated_at else None, "jours_detectes": jours}


# --- Saisie ------------------------------------------------------------------------------------------------

def deposer(db: Session, contenu: bytes, nom_fichier: str, premier: date, pris_le: date) -> PresenceCapture:
    if premier.day != 1:
        raise CaptureRefusee("Mois attendu au format AAAA-MM.")
    if premier > pris_le:
        raise CaptureRefusee("La capture ne peut pas montrer un mois postérieur au jour où elle a été faite.")
    if pris_le > date.today():
        raise CaptureRefusee("La date de la capture ne peut pas être dans le futur.")
    document, _ = documents.enregistrer(db, contenu, nom_fichier, "capture_presence")
    couverture = couverture_par_defaut(premier, pris_le)
    capture = PresenceCapture(property_id=logement(db).id, source="camera", month=premier, taken_on=pris_le,
                              document_id=document.id, covered_from=couverture[0] if couverture else None,
                              covered_to=couverture[1] if couverture else None)
    db.add(capture)
    db.flush()
    return capture


def valider(db: Session, capture: PresenceCapture, couvert_du: date, couvert_au: date, detectes: set[date],
            *, user_id: int | None = None, ip: str | None = None) -> PresenceCapture:
    """Enregistre les jours de la période couverte (détectés ou non) ; le jour de la capture, partiel, ne compte
    que s'il est coché. Rejouable : une nouvelle validation remplace les jours de cette capture."""
    fin_mois = _fin_mois(capture.month)
    if not (capture.month <= couvert_du <= couvert_au <= fin_mois):
        raise CaptureRefusee("La période couverte doit être comprise dans le mois de la capture.")
    if couvert_au >= capture.taken_on:
        raise CaptureRefusee("La période couverte doit s'arrêter la veille de la capture (journée en cours "
                             "incomplète) ; cochez le jour de la capture s'il porte une détection.")
    hors = [j for j in detectes if not (couvert_du <= j <= couvert_au or j == capture.taken_on)]
    if hors:
        raise CaptureRefusee(f"Jour coché hors de la période couverte : {min(hors):%d/%m/%Y}.")
    bien = logement(db)
    jours = {couvert_du + timedelta(days=i): False for i in range((couvert_au - couvert_du).days + 1)}
    jours.update({j: True for j in detectes})
    existants = {j.day: j for j in db.scalars(select(PresenceDay).where(
        PresenceDay.property_id == bien.id, PresenceDay.source == capture.source, PresenceDay.day.in_(jours)))}
    maintenant = datetime.now(UTC)
    for jour, detecte in jours.items():
        ligne = existants.get(jour)
        if ligne is None:
            db.add(PresenceDay(property_id=bien.id, source=capture.source, day=jour, detected=detecte,
                               capture_id=capture.id))
        else:
            ligne.detected, ligne.capture_id, ligne.updated_at = detecte, capture.id, maintenant
    capture.covered_from, capture.covered_to, capture.validated_at = couvert_du, couvert_au, maintenant
    db.flush()
    journaliser(db, "capture_presence_validee", user_id=user_id, ip=ip, entite=capture,
                apres={"couvert_du": couvert_du.isoformat(), "couvert_au": couvert_au.isoformat(),
                       "detectes": sorted(j.isoformat() for j in detectes)})
    return capture


def jours_detectes(db: Session, capture: PresenceCapture) -> list[str]:
    return sorted(j.day.isoformat() for j in db.scalars(select(PresenceDay).where(
        PresenceDay.capture_id == capture.id, PresenceDay.detected.is_(True))))


# --- Rappels (D24) -----------------------------------------------------------------------------------------

MOIS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
           "novembre", "décembre"]


def rappel(aujourd_hui: date) -> tuple[str, str] | None:
    """Le 1er : capture du mois écoulé ; le 15 : capture du mois en cours. Sinon, rien."""
    if aujourd_hui.day == 1:
        cible = (aujourd_hui - timedelta(days=1)).replace(day=1)
    elif aujourd_hui.day == 15:
        cible = aujourd_hui.replace(day=1)
    else:
        return None
    libelle = f"{MOIS_FR[cible.month - 1]} {cible.year}"
    return (f"Capture du calendrier de la caméra : {libelle}",
            f"Bonjour,\n\nC'est le moment de faire la capture du calendrier de la caméra pour {libelle} :\n\n"
            f"1. Application Tapo → caméra → onglet « Lecture » → calendrier, mois de {libelle}.\n"
            "2. Capture d'écran (bouton latéral + volume +).\n"
            "3. Mon Airbnb → Plus → Présence → « Ajouter une capture », puis cochez les jours marqués d'un point bleu "
            "et validez.\n\nLa caméra ne garde qu'environ 30 jours : au-delà, les jours sont perdus.")

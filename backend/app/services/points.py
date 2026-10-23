"""Points à discuter avec la conciergerie (D16) : brouillon neutre généré à partir des anomalies ouvertes,
relu et envoyé par le propriétaire lui-même — jamais d'envoi automatique de ces points."""

from datetime import date
from email.message import EmailMessage
from email.utils import formataddr, parseaddr

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Anomaly
from app.models.metier import EmailReminder
from app.services.audit import journaliser
from app.services.relances import _envoyer_smtp

# Intitulés destinés à la conciergerie : factuels, sans jugement
INTITULES = {
    "doublon": "Dépense possiblement comptée deux fois",
    "inhabituelle": "Montant à préciser",
    "retard": "Compte rendu en attente",
    "solde": "Versement des sommes revenant aux propriétaires",
    "seuil": "Dépense engagée au-delà du seuil d'accord préalable",
    "commission_loyer": "Commission : déduction du loyer",
    "internet": "Dépenses internet à préciser",
    "presence": "Occupation de l'appartement à préciser",
}


def selection_par_defaut(db: Session) -> list[Anomaly]:
    return list(db.scalars(select(Anomaly).where(Anomaly.status.in_(("ouverte", "en_discussion")),
                                                 Anomaly.severity.in_(("important", "a_verifier")))
                           .order_by(Anomaly.severity.desc(), Anomaly.period_month, Anomaly.id)))


def brouillon(db: Session, ids: list[int] | None = None) -> dict:
    anomalies = selection_par_defaut(db) if ids is None else \
        list(db.scalars(select(Anomaly).where(Anomaly.id.in_(ids)).order_by(Anomaly.period_month, Anomaly.id)))
    settings = get_settings()
    nom = parseaddr(settings.relance_destinataire)[0] or "Monsieur"
    points = []
    factures = [a for a in anomalies if a.rule_key == "justificatifs" and a.statement_id]
    for a in anomalies:
        if a in factures:
            continue
        titre = a.title
        if a.rule_key in INTITULES:
            titre = INTITULES[a.rule_key] + (f" : {a.title.split(' : ', 1)[1]}" if " : " in a.title else "")
        points.append((titre, a.message))
    if factures:  # un seul point pour toutes les factures manquantes des comptes rendus
        nombre = sum(len(a.details.get("depenses", [])) for a in factures)
        total = f"{sum((a.amount or 0 for a in factures), 0):,.0f}".replace(",", " ")
        numeros = ", ".join(a.title.split(" :")[0].replace("Compte rendu ", "") for a in factures)
        points.append(("Factures des dépenses", f"{nombre} dépense(s) pour {total} FCFA sans facture jointe dans les "
                                                f"comptes rendus {numeros} (article 3 du contrat)."))
    lignes = [f"{rang}. {titre}\n   {message}" for rang, (titre, message) in enumerate(points, start=1)]
    corps = (f"Bonjour {nom},\n\nAfin de mettre à jour le suivi de l'appartement de Zogbo, pourriez-vous m'apporter "
             f"des précisions sur les points suivants :\n\n" + "\n\n".join(lignes) +
             f"\n\nJe vous remercie par avance pour vos réponses et, le cas échéant, les justificatifs "
             f"correspondants.\n\nCordialement,\n{settings.relance_signature}\n")
    return {"objet": f"Points à éclaircir — gestion de l'appartement de Zogbo ({date.today():%m/%Y})",
            "corps": corps, "ids": [a.id for a in anomalies], "destinataire": settings.relance_destinataire}


def envoyer(db: Session, objet: str, corps: str, ids: list[int], *, user_id=None, ip=None, envoyeur=None) -> str:
    """Envoi décidé par le propriétaire ; les points envoyés passent « en discussion »."""
    settings = get_settings()
    if not (settings.smtp_user and settings.smtp_password and settings.relance_destinataire):
        raise HTTPException(409, "L'envoi d'e-mails n'est pas configuré sur le serveur.")
    message = EmailMessage()
    message["From"] = formataddr((settings.relance_signature, settings.smtp_user))
    message["To"] = settings.relance_destinataire
    message["Cc"] = settings.relance_copie or settings.smtp_user
    message["Subject"] = objet
    message.set_content(corps)
    try:
        (envoyeur or _envoyer_smtp)(message)
    except Exception as erreur:  # noqa: BLE001
        raise HTTPException(502, f"Envoi impossible ({type(erreur).__name__}). Rien n'a été modifié.") from None
    for a in db.scalars(select(Anomaly).where(Anomaly.id.in_(ids))):
        if a.status == "ouverte":
            a.status = "en_discussion"
    trace = EmailReminder(kind="points_a_discuter", period_start=date.today(), due_on=date.today(),
                          recipient=settings.relance_destinataire, copy_to=message["Cc"], subject=objet[:300],
                          status="envoye", message=f"{len(ids)} point(s)")
    db.add(trace)
    db.flush()
    journaliser(db, "points_envoyes_conciergerie", user_id=user_id, ip=ip, entite=trace,
                apres={"objet": objet, "anomalies": ids, "destinataire": settings.relance_destinataire})
    return f"Message envoyé à {settings.relance_destinataire} ({len(ids)} point(s))."

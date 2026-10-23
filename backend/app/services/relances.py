"""Relance automatique du compte rendu de la conciergerie (décision du 22/10/2026).

Règle : l'article 5 du contrat accorde 30 à 45 jours pour le compte rendu. Si aucun compte rendu postérieur
au dernier reçu n'a été saisi 45 jours après la fin de la dernière période, une relance est envoyée depuis
l'adresse du propriétaire à la conciergerie (propriétaire en copie), puis tous les 7 jours tant que le compte
rendu manque. Chaque envoi, réussi ou non, est journalisé. Rien n'est envoyé si RELANCE_ACTIVE n'est pas vrai.
"""

import smtplib
import ssl
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from email.message import EmailMessage
from email.utils import formataddr, parseaddr

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import ConciergeStatement
from app.models.metier import EmailReminder
from app.services.audit import journaliser


@dataclass(frozen=True)
class Relance:
    periode_debut: date  # début de la période dont le compte rendu manque
    echeance: date  # dernier jour du délai contractuel
    sujet: str
    corps: str


def relance_due(db: Session, aujourd_hui: date) -> Relance | None:
    """La relance à envoyer aujourd'hui, ou None (délai non dépassé, ou relance récente)."""
    settings = get_settings()
    dernier = db.scalar(select(ConciergeStatement).order_by(ConciergeStatement.period_end.desc()))
    if dernier is None:
        return None
    from app.services.contrat import conditions_applicables  # délai du contrat, sinon réglage par défaut

    conditions = conditions_applicables(db, dernier.period_end)
    delai = conditions.report_delay_days if conditions else settings.relance_delai_jours
    echeance = dernier.period_end + timedelta(days=delai)
    if aujourd_hui <= echeance:
        return None
    derniere_relance = db.scalar(select(func.max(EmailReminder.sent_at)).where(
        EmailReminder.period_start == dernier.period_end, EmailReminder.status == "envoye"))
    if derniere_relance and aujourd_hui < derniere_relance.date() + timedelta(days=settings.relance_intervalle_jours):
        return None
    nombre = db.scalar(select(func.count()).select_from(EmailReminder).where(
        EmailReminder.period_start == dernier.period_end, EmailReminder.status == "envoye")) or 0
    debut = f"{dernier.period_end:%d/%m/%Y}"
    nom = parseaddr(settings.relance_destinataire)[0] or "Monsieur"
    sujet = (f"{'Relance : ' if nombre else ''}Compte rendu de gestion – appartement de Zogbo – "
             f"période à partir du {debut}")
    corps = f"""Bonjour {nom},

Sauf erreur de ma part, je n'ai pas encore reçu le compte rendu de gestion de l'appartement de Zogbo pour la période débutant le {debut} (le précédent, n°{dernier.number}, couvrait la période jusqu'au {debut}).

L'article 5 de notre contrat prévoit un compte rendu périodique dans un délai maximum de 30 à 45 jours ; ce délai est arrivé à échéance le {echeance:%d/%m/%Y}.

Pourriez-vous me l'adresser dès que possible, accompagné :
- des factures et justificatifs des dépenses de la période (article 3 du contrat) ;
- du détail des séjours (dates, canal Airbnb ou direct, montants).

Je vous remercie par avance.

Cordialement,
{settings.relance_signature}

(Message de suivi envoyé automatiquement{f' – relance n°{nombre + 1}' if nombre else ''}.)
"""
    return Relance(dernier.period_end, echeance, sujet, corps)


def _envoyer_smtp(message: EmailMessage) -> None:
    settings = get_settings()
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(message)


def executer(db: Session, aujourd_hui: date | None = None, essai: bool = False, envoyeur=None) -> str:
    """Vérifie et, si besoin, envoie la relance. En mode essai, rien n'est envoyé ni enregistré."""
    settings = get_settings()
    jour = aujourd_hui or date.today()
    relance = relance_due(db, jour)
    if relance is None:
        return "Aucune relance à envoyer aujourd'hui."
    message = EmailMessage()
    message["From"] = formataddr((settings.relance_signature, settings.smtp_user))
    message["To"] = settings.relance_destinataire
    if settings.relance_copie:
        message["Cc"] = settings.relance_copie
    message["Subject"] = relance.sujet
    message.set_content(relance.corps)
    if essai:
        return f"[ESSAI — rien n'est envoyé]\nDe : {message['From']}\nÀ : {message['To']}\nCc : {message['Cc']}\n" \
               f"Objet : {relance.sujet}\n\n{relance.corps}"
    if not settings.relance_active:
        return "Relance due, mais les relances ne sont pas activées (RELANCE_ACTIVE=false)."
    if not (settings.smtp_user and settings.smtp_password and settings.relance_destinataire):
        return ("Relance due, mais l'envoi d'e-mails n'est pas configuré "
                "(SMTP_USER, SMTP_PASSWORD, RELANCE_DESTINATAIRE).")
    try:
        (envoyeur or _envoyer_smtp)(message)
        statut, detail = "envoye", None
    except Exception as erreur:  # noqa: BLE001 - toute erreur d'envoi est journalisée, sans le mot de passe
        statut, detail = "erreur", f"{type(erreur).__name__} : {str(erreur)[:300]}"
    # Date d'envoi = jour de référence du calcul : l'intervalle entre relances reste cohérent
    envoye_le = datetime.now(UTC) if aujourd_hui is None else datetime(jour.year, jour.month, jour.day, 12, tzinfo=UTC)
    trace = EmailReminder(sent_at=envoye_le, period_start=relance.periode_debut, due_on=relance.echeance,
                          recipient=settings.relance_destinataire, copy_to=settings.relance_copie,
                          subject=relance.sujet, status=statut, message=detail)
    db.add(trace)
    db.flush()
    journaliser(db, "relance_compte_rendu", entite=trace,
                apres={"statut": statut, "destinataire": settings.relance_destinataire, "objet": relance.sujet,
                       "a": datetime.now(UTC).isoformat()})
    return f"Relance {statut} à {settings.relance_destinataire}" + (f" ({detail})" if detail else "")

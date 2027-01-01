"""Relevé des rechargements internet Isocel dans la messagerie du propriétaire (Sprint 6, D17 et D18).

Lecture IMAP **en lecture seule** : le dossier est ouvert avec EXAMINE (aucune écriture possible), les messages
sont lus avec BODY.PEEK (ils ne sont pas marqués « lus »), et seuls deux expéditeurs sont recherchés. Un message
n'est retenu que si Gmail a authentifié son expéditeur (DKIM ou SPF du bon domaine) : un faux e-mail ne peut pas
ajouter de rechargement. Seuls la date, le compte, le montant et l'expiration sont conservés, pas le message.

Rapprochement (D18) : comparaison cumulée — à la fin de chaque compte rendu, le total déclaré en internet ne doit
pas dépasser le total des rechargements constatés depuis la mise en location, avec une tolérance de 15 jours (un
rechargement fait juste après la période est souvent déclaré dans le compte rendu en cours).
"""

import hashlib
import html
import imaplib
import re
import ssl
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from email import message_from_bytes, policy
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import ConciergeStatement, Expense, ExpenseCategory, InternetRecharge
from app.services.comptes_rendus import logement

ISOCEL = "sys-ara@isoceltelecom.net"
FEDAPAY = "no-reply@fedapay.com"
EXPEDITEURS = (ISOCEL, FEDAPAY)
BENIN = timezone(timedelta(hours=1))  # pas d'heure d'été au Bénin
TOLERANCE_JOURS = 15
DELAI_PAIEMENT_JOURS = 5  # un reçu FedaPay précède la confirmation Isocel de quelques jours au plus
MOIS_ANGLAIS = {m: i for i, m in enumerate(
    ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), start=1)}
RE_COMPTE = re.compile(r"compte\s+(\d{6,})")
RE_MONTANT = re.compile(r"recharg\w*\s+de\s+([\d.,]+)\s*FCFA", re.IGNORECASE)
RE_EXPIRATION = re.compile(r"jusqu.au\s+([A-Z][a-z]{2})\s+(\d{1,2})\s+(\d{4})\s+(\d{1,2}):(\d{2})\s*([AP]M)")


class ReleveImpossible(Exception):
    """Messagerie non configurée ou injoignable : message clair, aucune donnée effacée."""


@dataclass(frozen=True)
class Rechargement:
    compte: str
    le: datetime
    montant: Decimal
    jusqu_au: datetime
    message_id: str


# --- Lecture des messages -------------------------------------------------------------------------------------

def _texte(message: EmailMessage) -> str:
    partie = message.get_body(("html", "plain"))
    if partie is None:
        return ""
    brut = partie.get_payload(decode=True) or b""
    charset = partie.get_content_charset() or "utf-8"
    # Isocel annonce us-ascii mais envoie des apostrophes Windows (0x92) : cp1252 les lit sans perte
    texte = brut.decode("cp1252" if charset.lower() in ("us-ascii", "ascii") else charset, "replace")
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", texte)))


def _expediteur(message: EmailMessage) -> str:
    return parseaddr(str(message.get("From", "")))[1].lower()


def authentifie(message: EmailMessage) -> bool:
    """Vrai si le serveur de réception (Gmail) a validé DKIM ou SPF pour le domaine de l'expéditeur."""
    domaine = _expediteur(message).rpartition("@")[2]
    if not domaine:
        return False
    # Gmail place son résultat tout en haut des en-têtes, au-dessus de tout ce que l'expéditeur a pu écrire : seul le
    # PREMIER « Authentication-Results » fait foi. Un faux résultat glissé dans le message arrive toujours après.
    premier = next(iter(message.get_all("Authentication-Results", [])), None)
    if premier is None:
        return False
    resultat = re.sub(r"\s+", " ", str(premier)).lower()
    if not re.match(r"mx\.google\.com\b", resultat):
        return False
    return bool(re.search(rf"dkim=pass header\.i=@{re.escape(domaine)}\b", resultat)
                or re.search(rf"spf=pass .*?smtp\.mailfrom=\S*@{re.escape(domaine)}\b", resultat))


def _date_message(message: EmailMessage) -> datetime:
    le = parsedate_to_datetime(str(message["Date"]))
    return le.replace(tzinfo=UTC) if le.tzinfo is None else le


def _identifiant(message: EmailMessage, brut: bytes) -> str:
    return str(message.get("Message-ID") or "").strip()[:300] or "sha256:" + hashlib.sha256(brut).hexdigest()


def lire_rechargement(brut: bytes) -> Rechargement | None:
    """Confirmation de rechargement Isocel authentique → Rechargement ; tout autre message → None."""
    message = message_from_bytes(brut, policy=policy.default)
    if _expediteur(message) != ISOCEL or not authentifie(message):
        return None
    texte = _texte(message)
    compte, montant, fin = RE_COMPTE.search(texte), RE_MONTANT.search(texte), RE_EXPIRATION.search(texte)
    if not (compte and montant and fin):
        return None  # alertes d'expiration, messages commerciaux…
    mois, jour, annee, heure, minute, ampm = fin.groups()
    heure = int(heure) % 12 + (12 if ampm == "PM" else 0)
    jusqu_au = datetime(int(annee), MOIS_ANGLAIS[mois], int(jour), heure, int(minute), tzinfo=BENIN)
    valeur = Decimal(montant.group(1).replace(",", "")).quantize(Decimal("0.01"))
    return Rechargement(compte.group(1), _date_message(message), valeur, jusqu_au, _identifiant(message, brut))


def lire_paiement_en_ligne(brut: bytes) -> datetime | None:
    """Reçu FedaPay authentique d'un paiement à ISOCEL → date du paiement."""
    message = message_from_bytes(brut, policy=policy.default)
    if _expediteur(message) != FEDAPAY or not authentifie(message) or "ISOCEL" not in _texte(message).upper():
        return None
    return _date_message(message)


def _dossier_tous_messages(imap) -> str:
    """Le dossier « Tous les messages » de Gmail (nom traduit selon la langue) : messages archivés compris."""
    statut, lignes = imap.list()
    for ligne in lignes or []:
        ligne = ligne.decode() if isinstance(ligne, bytes) else str(ligne)
        if "\\All" in ligne:
            nom = ligne.rsplit(' "/" ', 1)[-1].strip()
            return nom if nom.startswith('"') else f'"{nom}"'
    return "INBOX"


def messages_imap(expediteurs: Iterable[str] = EXPEDITEURS, fabrique: Callable = imaplib.IMAP4_SSL) -> list[bytes]:
    settings = get_settings()
    if not (settings.smtp_user and settings.smtp_password):
        raise ReleveImpossible("messagerie non configurée (SMTP_USER, SMTP_PASSWORD)")
    try:
        imap = fabrique(settings.imap_host, 993, ssl_context=ssl.create_default_context(), timeout=60)
    except OSError as erreur:
        raise ReleveImpossible(f"messagerie injoignable ({type(erreur).__name__})") from None
    try:
        try:
            imap.login(settings.smtp_user, settings.smtp_password)
        except imaplib.IMAP4.error:
            raise ReleveImpossible("connexion refusée par la messagerie (mot de passe d'application ?)") from None
        statut, _ = imap.select(_dossier_tous_messages(imap), readonly=True)  # EXAMINE : lecture seule
        if statut != "OK":
            raise ReleveImpossible("dossier de la messagerie inaccessible")
        bruts = []
        for expediteur in expediteurs:
            statut, donnees = imap.uid("SEARCH", None, "FROM", f'"{expediteur}"')
            for uid in (donnees[0] or b"").split():
                statut, morceaux = imap.uid("FETCH", uid, "(BODY.PEEK[])")  # PEEK : non marqué comme lu
                bruts += [m[1] for m in morceaux if isinstance(m, tuple)]
        return bruts
    except (imaplib.IMAP4.error, OSError) as erreur:
        raise ReleveImpossible(f"lecture de la messagerie interrompue ({type(erreur).__name__})") from None
    finally:
        try:
            imap.logout()
        except Exception:  # noqa: BLE001, S110 - la déconnexion ne doit pas masquer le résultat
            pass


def relever(db: Session, source: Callable[[], list[bytes]] | None = None) -> dict:
    """Enregistre les nouveaux rechargements ; rejouable sans doublon. Lève ReleveImpossible."""
    bruts = (source or messages_imap)()
    bien = logement(db)
    connus = {r.message_id: r for r in db.scalars(select(InternetRecharge))}
    vus, ajoutes, paiements, ignores = set(), 0, [], 0
    for brut in bruts:
        if (paiement := lire_paiement_en_ligne(brut)) is not None:
            paiements.append(paiement)
            continue
        r = lire_rechargement(brut)
        if r is None:
            ignores += 1
            continue
        if r.message_id in connus or r.message_id in vus:
            continue
        vus.add(r.message_id)
        connus[r.message_id] = InternetRecharge(
            property_id=bien.id, account_number=r.compte, recharged_at=r.le, amount=r.montant,
            valid_until=r.jusqu_au, message_id=r.message_id)
        db.add(connus[r.message_id])
        ajoutes += 1
    for paiement in sorted(paiements):  # reçu FedaPay → rechargement confirmé dans les jours qui suivent
        candidats = [r for r in connus.values() if r.paid_online_at is None
                     and timedelta(0) <= r.recharged_at - paiement <= timedelta(days=DELAI_PAIEMENT_JOURS)]
        if candidats:
            min(candidats, key=lambda r: r.recharged_at).paid_online_at = paiement
    db.flush()
    return {"messages": len(bruts), "nouveaux": ajoutes, "total": len(connus), "paiements_en_ligne": len(paiements),
            "autres_messages": ignores}


# --- Rapprochement avec les comptes rendus -------------------------------------------------------------------

def _jour(moment: datetime) -> date:
    return moment.astimezone(BENIN).date()


def _effectif(r: InternetRecharge) -> date:
    """Jour du rechargement : le paiement en ligne s'il est connu (la confirmation Isocel peut arriver plus tard)."""
    return _jour(min(r.recharged_at, r.paid_online_at or r.recharged_at))


def coupures(recharges: list[InternetRecharge], aujourd_hui: date) -> list[dict]:
    resultat, couvert = [], None
    for r in sorted(recharges, key=_effectif):
        if couvert is not None and _effectif(r) > _jour(couvert):
            resultat.append({"du": _jour(couvert).isoformat(), "au": _effectif(r).isoformat(),
                             "jours": (_effectif(r) - _jour(couvert)).days, "en_cours": False})
        couvert = max(couvert or r.valid_until, r.valid_until)
    if couvert is not None and aujourd_hui > _jour(couvert):
        resultat.append({"du": _jour(couvert).isoformat(), "au": None,
                         "jours": (aujourd_hui - _jour(couvert)).days, "en_cours": True})
    return resultat


def rapprochement(db: Session, aujourd_hui: date | None = None) -> dict:
    aujourd_hui = aujourd_hui or date.today()
    recharges = list(db.scalars(select(InternetRecharge).order_by(InternetRecharge.recharged_at)))
    comptes = list(db.scalars(select(ConciergeStatement).order_by(ConciergeStatement.period_start)))
    categorie = db.scalar(select(ExpenseCategory.id).where(ExpenseCategory.system_key == "internet"))
    declares: dict[int, Decimal] = {}
    for d in db.scalars(select(Expense).where(Expense.category_id == categorie, Expense.status != "annule",
                                              Expense.statement_id.is_not(None))):
        declares[d.statement_id] = declares.get(d.statement_id, Decimal(0)) + d.amount_total
    debut = comptes[0].period_start if comptes else None
    lignes, cumul_declare, depassement = [], Decimal(0), None
    for c in comptes:
        dans_periode = [r for r in recharges if c.period_start <= _effectif(r) < c.period_end]
        limite = c.period_end + timedelta(days=TOLERANCE_JOURS)
        cumul_recharge = sum((r.amount for r in recharges if debut <= _effectif(r) < limite), Decimal(0))
        declare = declares.get(c.id, Decimal(0))
        cumul_declare += declare
        ecart = cumul_declare - cumul_recharge
        lignes.append({"numero": c.number, "statement_id": c.id, "debut": c.period_start.isoformat(),
                       "fin": c.period_end.isoformat(), "declare": str(declare),
                       "rechargements": [_effectif(r).isoformat() for r in dans_periode],
                       "recharge": str(sum((r.amount for r in dans_periode), Decimal(0))),
                       "cumul_declare": str(cumul_declare), "cumul_recharge": str(cumul_recharge),
                       "ecart_cumule": str(ecart)})
        if recharges and ecart > 1 and (depassement is None or ecart > Decimal(depassement["ecart_cumule"])):
            depassement = lignes[-1]
    fin = comptes[-1].period_end if comptes else None
    periode = [r for r in recharges if debut and debut <= _effectif(r) < fin]
    return {
        "recharges": [{"id": r.id, "le": r.recharged_at.isoformat(), "jour": _effectif(r).isoformat(),
                       "compte": r.account_number, "montant": str(r.amount),
                       "jusqu_au": r.valid_until.astimezone(BENIN).strftime("%Y-%m-%dT%H:%M"),
                       "paye_en_ligne": r.paid_online_at is not None} for r in recharges],
        "coupures": coupures(recharges, aujourd_hui),
        "comptes_rendus": lignes,
        "totaux": {"declare": str(cumul_declare), "recharge_periode": str(sum((r.amount for r in periode),
                                                                             Decimal(0))),
                   "nombre_periode": len(periode)},
        "depassement": depassement,
        "tolerance_jours": TOLERANCE_JOURS,
    }

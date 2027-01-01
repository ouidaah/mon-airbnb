"""Rapport mensuel (Sprint 5, D15) : page, PDF, et envoi au seul propriétaire le 15 du mois suivant."""

import io
from datetime import date, timedelta
from decimal import Decimal
from email.message import EmailMessage
from email.utils import formataddr
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Anomaly, ConciergeStatement, Expense, Payout
from app.services import comptes_rendus
from app.services.euros import MENTION as MENTION_EUROS
from app.services.euros import texte_euros
from app.services.relances import _envoyer_smtp
from app.services.tableau import tableau_de_bord

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
        "décembre"]
FIABILITE = {"verifie": "vérifié", "declare": "déclaré", "estime": "estimé", "indisponible": "non disponible"}
AVERTISSEMENT = ("Résultat d'exploitation estimé à partir des comptes rendus de la conciergerie : estimation de "
                 "gestion, ce n'est pas un résultat fiscal.")


def rapport_mensuel(db: Session, annee: int, mois: int, masquees: frozenset[str] = frozenset()) -> dict:
    cle = f"{annee}-{mois:02d}"
    premier = date(annee, mois, 1)
    suivant = date(annee + (mois == 12), mois % 12 + 1, 1)
    tableau = tableau_de_bord(db, cle, cle)
    comptes = [s.number for s in db.scalars(select(ConciergeStatement).where(
        ConciergeStatement.period_start < suivant, ConciergeStatement.period_end > premier)
        .order_by(ConciergeStatement.number))]
    versements = [{"date": v.payout_date.isoformat(), "montant": str(v.amount), "devise": v.currency}
                  for v in db.scalars(select(Payout).where(Payout.payout_date >= premier,
                                                           Payout.payout_date < suivant))]
    a_verifier = [{"date": d.expense_date.isoformat(), "libelle": d.label, "montant": str(d.amount_total)}
                  for d in db.scalars(select(Expense).where(Expense.status == "a_verifier",
                                                            Expense.expense_date < suivant))]
    anomalies = [{"titre": a.title, "message": a.message, "gravite": a.severity, "statut": a.status}
                 for a in db.scalars(select(Anomaly).where(
                     Anomaly.status.in_(("ouverte", "en_discussion")),
                     (Anomaly.period_month == premier) | Anomaly.rule_key.in_(("retard", "solde")),
                     Anomaly.rule_key.not_in(masquees))
                     .order_by(Anomaly.severity.desc(), Anomaly.id))]
    solde = comptes_rendus.solde(db)
    return {"mois": cle, "libelle": f"{MOIS[mois - 1]} {annee}", "couverture": tableau["mois"][0]["couverture"],
            "comptes_rendus": comptes, "indicateurs": tableau["indicateurs"], "categories": tableau["categories"],
            "versements": versements, "solde_du": str(solde.solde_du_declare), "depenses_a_verifier": a_verifier,
            "anomalies": anomalies, "avertissements": tableau["avertissements"], "mention": AVERTISSEMENT}


def de(libelle: str) -> str:
    """« de juin 2026 », « d'août 2026 » (élision devant une voyelle)."""
    return f"d'{libelle}" if libelle[:1] in "aeiouéè" else f"de {libelle}"


def _date_fr(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


_BALISES_AUTORISEES = ("b", "i", "br/")


def _texte(valeur: str) -> str:
    """Texte prêt pour un Paragraph ReportLab : caractères compatibles avec la police PDF standard, et seul le balisage
    de mise en forme interne (gras, italique, saut de ligne) est conservé. Tout le reste, y compris <img> (qui ferait
    lire une URL ou un fichier local à ReportLab), est du texte : les données saisies ou importées n'y touchent pas."""
    valeur = escape(valeur)
    for balise in _BALISES_AUTORISEES:
        ouvrante, fermante = f"&lt;{balise}&gt;", f"&lt;/{balise}&gt;"
        valeur = valeur.replace(ouvrante, f"<{balise}>")
        if not balise.endswith("/"):
            valeur = valeur.replace(fermante, f"</{balise}>")
    for avant, apres in ((" ", " "), (" ", " "), ("→", "->"), ("≈", "env."), ("−", "-"), ("…", "...")):
        valeur = valeur.replace(avant, apres)
    return valeur


def _fcfa(valeur: str | None) -> str:
    """« 3 221 158 FCFA (4 911 €) » : montant en FCFA suivi de son équivalent en euros."""
    if valeur is None:
        return "-"
    return f"{Decimal(valeur):,.0f}".replace(",", " ") + f" FCFA ({texte_euros(valeur)})"


def _valeur(i: dict) -> str:
    if i["valeur"] is None:
        return "non disponible"
    if i["unite"] == "XOF":
        return _fcfa(i["valeur"])
    if i["unite"] == "%":
        return i["valeur"].replace(".", ",") + " %"
    return i["valeur"].replace(".", ",") + (" nuits" if i["unite"] == "nuits" else "")


def pdf(r: dict) -> bytes:
    styles = getSampleStyleSheet()
    tampon = io.BytesIO()
    doc = SimpleDocTemplate(tampon, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=f"Mon Airbnb - rapport {de(r['libelle'])}")
    style_table = TableStyle([("FONTSIZE", (0, 0), (-1, -1), 9), ("GRID", (0, 0), (-1, -1), 0.3, colors.lightgrey),
                              ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2f0")),
                              ("VALIGN", (0, 0), (-1, -1), "TOP")])
    p = lambda texte, style="BodyText": Paragraph(_texte(texte), styles[style])  # noqa: E731
    couverture = {"complet": "complet", "partiel": "partiel", "non_couvert": "non couvert"}[r["couverture"]]
    elements = [p(f"Mon Airbnb - rapport {de(r['libelle'])}", "Title"),
                p(f"Appartement de Zogbo. Comptes rendus : "
                  f"{', '.join(f'n°{n}' for n in r['comptes_rendus']) or 'aucun'} (mois {couverture})."),
                p(r["mention"], "Italic"), Spacer(1, 4 * mm),
                p("Indicateurs du mois", "Heading2")]
    lignes = [["Indicateur", "Valeur", "Fiabilité"]] + [
        [p(i["libelle"]), _texte(_valeur(i)), FIABILITE[i["fiabilite"]]] for i in r["indicateurs"]]
    elements += [Table(lignes, colWidths=[75 * mm, 65 * mm, 30 * mm], style=style_table), Spacer(1, 4 * mm)]
    if r["categories"]:
        elements += [p("Dépenses par catégorie (commission comprise)", "Heading2"),
                     Table([["Catégorie", "Montant"]] + [[p(c["nom"]), _fcfa(c["montant"])] for c in r["categories"]],
                           colWidths=[120 * mm, 50 * mm], style=style_table), Spacer(1, 4 * mm)]
    elements += [p("Versements et sommes dues", "Heading2"),
                 p(f"Versements reçus ce mois : {len(r['versements'])} "
                   f"({_fcfa(str(sum(Decimal(v['montant']) for v in r['versements'])))}). "
                   f"Solde dû par la conciergerie à ce jour : {_fcfa(r['solde_du'])}.")]
    if r["anomalies"]:
        elements += [Spacer(1, 4 * mm), p("Points à vérifier (ce ne sont pas des conclusions)", "Heading2")]
        elements += [p(f"<b>{a['titre']}</b> - {a['message']}") for a in r["anomalies"]]
    if r["depenses_a_verifier"]:
        elements += [Spacer(1, 4 * mm), p("Dépenses au statut « à vérifier »", "Heading2")]
        elements += [p(f"{_date_fr(d['date'])} - {d['libelle']} : {_fcfa(d['montant'])}")
                     for d in r["depenses_a_verifier"]]
    for a in r["avertissements"]:
        elements.append(p(f"Note : {a}", "Italic"))
    elements.append(p(MENTION_EUROS, "Italic"))
    doc.build(elements)
    return tampon.getvalue()


def mois_precedent(jour: date) -> tuple[int, int]:
    veille = jour.replace(day=1) - timedelta(days=1)
    return veille.year, veille.month


def envoyer(db: Session, annee: int, mois: int, essai: bool = False, envoyeur=None) -> str:
    """Envoie le rapport au seul propriétaire (adresse SMTP_USER), PDF en pièce jointe."""
    settings = get_settings()
    r = rapport_mensuel(db, annee, mois)
    contenu = pdf(r)
    message = EmailMessage()
    message["From"] = formataddr(("Mon Airbnb", settings.smtp_user))
    message["To"] = settings.smtp_user
    message["Subject"] = f"Mon Airbnb – rapport {de(r['libelle'])}"
    resume = "\n".join(f"- {i['libelle']} : {_valeur(i)} ({FIABILITE[i['fiabilite']]})" for i in r["indicateurs"][:8])
    message.set_content(f"Rapport {de(r['libelle'])} en pièce jointe.\n\n{resume}\n\n{len(r['anomalies'])} point(s) à "
                        f"vérifier. {r['mention']}\n")
    message.add_attachment(contenu, maintype="application", subtype="pdf",
                           filename=f"mon-airbnb-rapport-{r['mois']}.pdf")
    if essai:
        return f"[ESSAI] Rapport {r['mois']} : PDF de {len(contenu) // 1024} Ko, {len(r['anomalies'])} point(s)."
    if not (settings.smtp_user and settings.smtp_password):
        return "Rapport non envoyé : e-mail non configuré."
    (envoyeur or _envoyer_smtp)(message)
    return f"Rapport {r['mois']} envoyé à {settings.smtp_user}."

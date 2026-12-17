"""PDF « déclaré / corrigé » à adresser à la conciergerie, un par compte rendu (« point »), et un récapitulatif.

Pour chaque compte rendu : ce que la conciergerie a déclaré (séjours, charges, bénéfice, commission, part du
propriétaire), puis la correction proposée : les entrées remboursent d'abord le loyer (mois entiers dus le 5, sans
prorata ; reste d'avant + loyer du point), le manque est reporté au point suivant, et la commission est recalculée sur
ce qui reste. Les chiffres sont ceux de services/regularisation.py, donc ceux de l'écran « Régularisation ».

Le loyer est payé par le propriétaire lui-même : la conciergerie le lui rembourse sur les entrées. Part corrigée =
part déclarée + commission prise en trop.
Ton neutre : une proposition de correction, pas une accusation.
"""

import io
from datetime import date
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import ConciergeStatement, Payout
from app.services import comptes_rendus
from app.services.contrat import conditions_applicables
from app.services.rapports import _texte
from app.services.regularisation import regularisation

MOTIF = ("Article 5 du contrat : toutes les charges de l'appartement, fixes et variables, entrent dans le calcul du "
         "bénéfice. Le loyer et les charges locatives en font partie. Ils se comptent en mois entiers de 337 500 FCFA, "
         "dus le 5 de chaque mois, sans prorata. Les entrées les remboursent en premier : ce qui manque est reporté "
         "au point suivant, et aucune commission n'est due tant que le loyer n'est pas payé.")
RAPPEL = ("Le loyer est payé par le propriétaire, puis remboursé par la conciergerie sur les entrées. La commission, "
          "arrondie à l'unité inférieure, ne porte que sur ce qui reste une fois le loyer payé. Aucun report de "
          "déficit n'est appliqué (non prévu au contrat) : seul le loyer impayé se reporte.")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
        "décembre")


class PointIntrouvable(LookupError):
    pass


def _d(valeur) -> Decimal:
    return Decimal(str(valeur)) if valeur is not None else Decimal(0)


def _fr(jour: date) -> str:
    return f"{jour:%d/%m/%Y}"


def _amortissement(db: Session, s: ConciergeStatement, regularisees: list[dict]) -> dict | None:
    """Cumuls jusqu'à ce compte rendu inclus, comme les lignes « Chiffre d'affaires / Bénéfice / Retour sur
    investissement » de la conciergerie : déclarés, puis recalculés avec la commission corrigée. Le loyer que la
    conciergerie rembourse au propriétaire ne fait que compenser celui qu'il a payé : il n'amortit pas
    l'investissement, d'où la part nette de loyer (comme le n°1 corrigé de la conciergerie : 10 607 130 − 91 807)."""
    conditions = conditions_applicables(db, s.period_start)
    valeur = conditions.investment_value if conditions else None
    if valeur is None:
        return None
    ca = parts = Decimal(0)
    for c in comptes_rendus.tous(db):
        if c.number > s.number:
            break
        ca += c.chiffre_affaires
        parts += c.declare.owner_amount if c.declare.owner_amount is not None else c.part_proprietaire_theorique
    ecarts = sum((_d(x["ecart"]) - _d(x["loyer"]) for x in regularisees if x["numero"] <= s.number), Decimal(0))
    recu = Decimal(db.scalar(select(func.coalesce(func.sum(Payout.amount), 0)).where(Payout.payer == "conciergerie")))
    return {"valeur": valeur, "ca_declare": s.declared_cumulative_revenue, "ca": ca,
            "parts_declarees": s.declared_cumulative_profit, "parts_corrigees": parts + ecarts,
            "reste_declare": s.declared_remaining, "reste_corrige": valeur - parts - ecarts, "recu": recu}


def point(db: Session, statement_id: int) -> dict:
    """Données d'un compte rendu : déclaré, correction (loyer de la période, détail par quittance), écarts."""
    s = db.get(ConciergeStatement, statement_id)
    if s is None:
        raise PointIntrouvable("Compte rendu introuvable.")
    regularisees = regularisation(db)["lignes"]
    ligne = next((x for x in regularisees if x["statement_id"] == statement_id), None)
    if ligne is None:
        raise PointIntrouvable("Le contrat en vigueur pour cette période ne prévoit pas de déduire le loyer.")
    controle = comptes_rendus.detail(db, s, avec_lignes=False)
    conditions = conditions_applicables(db, s.period_start)
    lignes = sorted(s.lines, key=lambda x: x.position)
    sejours = [(x.label_as_written, x.amount_as_written) for x in lignes if x.kind == "sejour"]
    charges = [(x.label_as_written, x.amount_as_written) for x in lignes if x.kind == "charge"]
    echeances = [(date.fromisoformat(e["date"]), _d(e["montant"])) for e in ligne["echeances"]]
    a_partir = conditions.rent_counted_from
    benefice, loyer = _d(ligne["benefice"]), _d(ligne["loyer"])
    prise, recalculee = _d(ligne["commission_prise"]), _d(ligne["commission_recalculee"])
    part_declaree = s.declared_owner_amount if s.declared_owner_amount is not None else benefice - prise
    return {
        "numero": s.number, "debut": s.period_start, "fin": s.period_end, "jours": (s.period_end - s.period_start).days,
        "taux": s.commission_rate, "sejours": sejours, "charges": charges,
        "ca": s.declared_revenue if s.declared_revenue is not None else controle.chiffre_affaires,
        "total_charges": s.declared_expenses if s.declared_expenses is not None else controle.charges,
        "benefice": benefice, "commission": prise, "part": part_declaree,
        "loyer": loyer, "echeances": echeances, "reste_avant": _d(ligne["reste_avant"]),
        "loyer_du": _d(ligne["loyer_du"]), "a_payer": _d(ligne["a_payer"]), "reste": _d(ligne["reste"]),
        "loyer_a_partir_du": a_partir if a_partir and a_partir > s.period_start else None,
        "investissement": conditions.investment_value, "benefice_corrige": benefice - loyer,
        "commission_corrigee": recalculee, "ecart": prise - recalculee,
        "part_corrigee": part_declaree + prise - recalculee,
        "ecarts_calcul": [e.libelle for e in controle.ecarts],
        "amortissement": _amortissement(db, s, regularisees),
    }


def _de_mois(jour: date) -> str:
    """« de novembre 2025 », « d'août 2026 » : l'élision devant une voyelle."""
    nom = MOIS[jour.month - 1]
    return f"{'d' + chr(39) if nom[0] in 'aeiou' else 'de '}{nom} {jour.year}"


def _libelle_loyer(echeances: list[tuple[date, Decimal]]) -> str:
    """« Loyer de novembre 2025 », « Loyers d'août 2026 et de septembre 2026 », ou « Aucun loyer échu »."""
    if not echeances:
        return "Aucun loyer échu pendant ce point"
    return ("Loyer " if len(echeances) == 1 else "Loyers ") + " et ".join(_de_mois(d) for d, _ in echeances)


def _pourcentage(partie: Decimal, total: Decimal) -> str:
    return f"{partie * 100 / total:.1f} %".replace(".", ",") if total else "-"


def _ecart(apres: Decimal | None, avant: Decimal | None) -> str:
    return "-" if apres is None or avant is None or apres == avant else _fcfa(apres - avant, True)


def _fcfa(valeur: Decimal | None, signe: bool = False) -> str:
    if valeur is None:
        return "-"
    texte = f"{abs(valeur):,.0f}".replace(",", " ") + " FCFA"
    if valeur < 0:
        return "- " + texte
    return ("+ " if signe and valeur > 0 else "") + texte


def _styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle("Cellule", parent=styles["BodyText"], fontSize=9, leading=11, spaceAfter=0))
    styles.add(ParagraphStyle("Texte", parent=styles["BodyText"], fontSize=9.5, leading=12.5))
    styles.add(ParagraphStyle("Note", parent=styles["Italic"], fontSize=8.5, leading=11))
    styles["Title"].fontSize, styles["Title"].leading, styles["Title"].spaceAfter = 16, 20, 4
    styles["Heading2"].fontSize, styles["Heading2"].spaceBefore, styles["Heading2"].spaceAfter = 12, 6, 4
    return styles


def _elements(p: dict, styles) -> list:
    """Une page : déclaré, puis déclaré / corrigé / écart, puis le détail du loyer."""
    texte = lambda t, style="Texte": Paragraph(_texte(t), styles[style])  # noqa: E731
    para = lambda t: Paragraph(_texte(t), styles["Cellule"])  # noqa: E731
    taux = f"{p['taux'] * 100:.0f} %"
    grille = TableStyle([("FONTSIZE", (0, 0), (-1, -1), 9), ("GRID", (0, 0), (-1, -1), 0.3, colors.lightgrey),
                         ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2f0")),
                         ("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                         ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)])
    elements = [texte(f"Compte rendu n°{p['numero']} : proposition de correction", "Title"),
                texte(f"Période du {_fr(p['debut'])} au {_fr(p['fin'])} ({p['jours']} jours). Appartement de Zogbo."),
                texte("1. Ce que vous avez déclaré", "Heading2")]
    lignes = [["Séjours", "Montant"]] + [[para(nom), _fcfa(m)] for nom, m in p["sejours"]]
    lignes += [[para("<b>Chiffre d'affaires</b>"), _fcfa(p["ca"])]]
    lignes += [["Charges", ""]] + [[para(nom), _fcfa(m)] for nom, m in p["charges"]]
    lignes += [[para("<b>Total des charges</b>"), _fcfa(p["total_charges"])],
               [para("<b>Bénéfice (Total 1)</b>"), _fcfa(p["benefice"])],
               [para(f"<b>Commission ({taux})</b>"), _fcfa(p["commission"])],
               [para("<b>Part du propriétaire (Total 2)</b>"), _fcfa(p["part"])]]
    titre_charges = len(p["sejours"]) + 2  # ligne « Charges » du tableau
    style_declare = TableStyle([*grille.getCommands(),
                                ("BACKGROUND", (0, titre_charges), (-1, titre_charges), colors.HexColor("#eef2f0"))])
    elements += [Table(lignes, colWidths=[120 * mm, 50 * mm], style=style_declare)]

    elements += [texte("2. Correction proposée : loyer intégré, commission recalculée", "Heading2"),
                 texte(MOTIF), Spacer(1, 2 * mm)]
    if p["loyer_a_partir_du"]:
        elements += [texte(f"Comme convenu, le loyer antérieur au {_fr(p['loyer_a_partir_du'])} fait partie de "
                           f"l'investissement de départ ({_fcfa(p['investissement'])}) : il n'est pas remboursé ici, "
                           f"seul le loyer à partir du {_fr(p['loyer_a_partir_du'])} l'est.", "Note"),
                     Spacer(1, 2 * mm)]
    comparaison = [
        ["", "Déclaré", "Corrigé", "Écart"],
        [para("Chiffre d'affaires"), _fcfa(p["ca"]), _fcfa(p["ca"]), "-"],
        [para("Charges déclarées"), _fcfa(p["total_charges"]), _fcfa(p["total_charges"]), "-"],
        [para("Loyer et charges locatives remboursés par les entrées"), "non compté", _fcfa(p["loyer"]),
         _fcfa(p["loyer"], True)],
        [para("<b>Bénéfice servant au calcul de la commission</b>"), _fcfa(p["benefice"]), _fcfa(p["benefice_corrige"]),
         _fcfa(p["benefice_corrige"] - p["benefice"], True)],
        [para(f"<b>Commission ({taux})</b>"), _fcfa(p["commission"]), _fcfa(p["commission_corrigee"]),
         _fcfa(p["commission_corrigee"] - p["commission"], True)],
        [para("<b>Part revenant au propriétaire</b>"), _fcfa(p["part"]), _fcfa(p["part_corrigee"]),
         _fcfa(p["part_corrigee"] - p["part"], True)],
    ]
    elements += [Table(comparaison, colWidths=[76 * mm, 32 * mm, 32 * mm, 30 * mm], style=TableStyle([
        *grille.getCommands(), ("BACKGROUND", (0, 6), (-1, 6), colors.HexColor("#fff7e0"))])), Spacer(1, 2 * mm),
        texte(f"Commission à régulariser pour cette période : <b>{_fcfa(p['ecart'])}</b>."), texte(RAPPEL, "Note")]

    # Le loyer, d'un point à l'autre : à payer, disponible, payé, reste reporté
    loyer = [["Le loyer de ce point", "Montant"],
             [para("Reste du point précédent"), _fcfa(p["reste_avant"])],
             [para("+ " + _libelle_loyer(p["echeances"])), _fcfa(p["loyer_du"])],
             [para("<b>= Loyer à payer</b>"), _fcfa(p["a_payer"])],
             [para("Argent disponible (entrées − dépenses hors loyer)"), _fcfa(p["benefice"])],
             [para("<b>Loyer payé par les entrées</b>"), _fcfa(p["loyer"])],
             [para(f"<b>➜ Reste à reporter au point n°{p['numero'] + 1}</b>"), _fcfa(p["reste"])]]
    elements += [Spacer(1, 2 * mm), KeepTogether([
        Table(loyer, colWidths=[120 * mm, 50 * mm], style=TableStyle([
            *grille.getCommands(), ("BACKGROUND", (0, 3), (-1, 3), colors.HexColor("#eef2f0")),
            ("BACKGROUND", (0, 6), (-1, 6), colors.HexColor("#fff7e0"))])),
        Spacer(1, 1 * mm),
        texte("Si l'argent disponible ne couvre pas le loyer à payer, on paie ce qui est possible et le reste est "
              "reporté ; la commission ne se calcule qu'une fois le loyer payé.", "Note")])]

    a = p["amortissement"]
    if a:
        cumuls = [
            ["", "Déclaré", "Corrigé", "Écart"],
            [para("Chiffre d'affaires cumulé"), _fcfa(a["ca_declare"]), _fcfa(a["ca"]),
             _ecart(a["ca"], a["ca_declare"])],
            [para("Bénéfice cumulé du propriétaire, loyer déduit (« Bénéfice »)"), _fcfa(a["parts_declarees"]),
             _fcfa(a["parts_corrigees"]), _ecart(a["parts_corrigees"], a["parts_declarees"])],
            [para(f"<b>Reste à amortir</b> sur {_fcfa(a['valeur'])}"), _fcfa(a["reste_declare"]),
             _fcfa(a["reste_corrige"]), _ecart(a["reste_corrige"], a["reste_declare"])],
            [para("Part de l'investissement amortie"),
             _pourcentage(a["valeur"] - a["reste_declare"], a["valeur"]) if a["reste_declare"] is not None else "-",
             _pourcentage(a["valeur"] - a["reste_corrige"], a["valeur"]), ""],
        ]
        elements += [Spacer(1, 1 * mm), KeepTogether([
            texte(f"3. Amortissement de l'investissement, à la fin du compte rendu n°{p['numero']}", "Heading2"),
            Table(cumuls, colWidths=[76 * mm, 32 * mm, 32 * mm, 30 * mm], style=TableStyle([
                *grille.getCommands(), ("BACKGROUND", (0, 3), (-1, 3), colors.HexColor("#fff7e0"))])),
            Spacer(1, 2 * mm),
            texte(f"Colonne « Corrigé » : cumuls recalculés à partir des comptes rendus n°1 à n°{p['numero']}, "
                  "commission corrigée et loyer déduit : le loyer remboursé ne fait que compenser celui payé par le "
                  "propriétaire, il n'amortit pas l'investissement. L'écart comprend aussi les éventuelles erreurs de "
                  "report des cumuls. Ces cumuls reposent sur les parts annoncées dans les comptes rendus. "
                  f"Sommes effectivement versées au propriétaire à ce jour : <b>{_fcfa(a['recu'])}</b>, soit "
                  f"{_pourcentage(a['recu'], a['valeur'])} de l'investissement réellement récupéré.", "Note")])]
    detail = [["Loyer et charges locatives", "Dû le", "Montant du mois"]]
    detail += [[para("Loyer " + _de_mois(d)), _fr(d), _fcfa(m)] for d, m in p["echeances"]]
    detail += [[para("<b>Loyer échu pendant ce point</b>"), "", _fcfa(p["loyer_du"])]]
    elements += [Spacer(1, 2 * mm), KeepTogether([texte("Annexe : mois de loyer échus pendant ce point", "Heading2"),
                                                  Table(detail, colWidths=[90 * mm, 40 * mm, 40 * mm],
                                                        style=grille)])]
    if p["ecarts_calcul"]:
        elements.append(texte("Par ailleurs, le recalcul des totaux de votre compte rendu diffère sur : "
                              + ", ".join(p["ecarts_calcul"]) + ".", "Note"))
    return elements


def _document(titre: str) -> tuple[io.BytesIO, SimpleDocTemplate]:
    tampon = io.BytesIO()
    return tampon, SimpleDocTemplate(tampon, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                                     bottomMargin=16 * mm, title=_texte(titre), author="Propriétaire - Mon Airbnb")


def pdf_point(db: Session, statement_id: int) -> tuple[bytes, int]:
    p = point(db, statement_id)
    tampon, doc = _document(f"Compte rendu n°{p['numero']} - proposition de correction")
    doc.build(_elements(p, _styles()))
    return tampon.getvalue(), p["numero"]


def _recap_amortissement(dernier: dict, para) -> list:
    a = dernier["amortissement"]
    if not a:
        return []
    return [Spacer(1, 2 * mm), para(
        f"Amortissement de l'investissement ({_fcfa(a['valeur'])}) à la fin du compte rendu n°{dernier['numero']} : "
        f"reste à amortir déclaré <b>{_fcfa(a['reste_declare'])}</b>, corrigé <b>{_fcfa(a['reste_corrige'])}</b>. "
        f"Sommes effectivement versées au propriétaire à ce jour : <b>{_fcfa(a['recu'])}</b>.")]


def pdf_tous(db: Session) -> bytes:
    """Récapitulatif de tous les comptes rendus, puis une page par compte rendu."""
    styles = _styles()
    para = lambda texte, style="Texte": Paragraph(_texte(texte), styles[style])  # noqa: E731
    points = [point(db, s.id) for s in db.scalars(select(ConciergeStatement).order_by(ConciergeStatement.number))
              if any(x["statement_id"] == s.id for x in regularisation(db)["lignes"])]
    if not points:
        raise PointIntrouvable("Aucun compte rendu concerné par la déduction du loyer.")
    recap = [["N°", "Période", "Commission déclarée", "Commission corrigée", "À régulariser"]]
    recap += [[str(p["numero"]), f"{_fr(p['debut'])} - {_fr(p['fin'])}", _fcfa(p["commission"]),
               _fcfa(p["commission_corrigee"]), _fcfa(p["ecart"])] for p in points]
    total = sum((p["ecart"] for p in points), Decimal(0))
    recap += [["", para("<b>Total</b>"), _fcfa(sum((p["commission"] for p in points), Decimal(0))),
               _fcfa(sum((p["commission_corrigee"] for p in points), Decimal(0))), _fcfa(total)]]
    parts = sum((p["part"] for p in points), Decimal(0))
    elements = [para("Comptes rendus : proposition de correction de la commission", "Title"),
                para(f"Appartement de Zogbo. Comptes rendus n°{points[0]['numero']} à n°{points[-1]['numero']}."),
                Spacer(1, 3 * mm), para(MOTIF), Spacer(1, 3 * mm),
                Table(recap, colWidths=[12 * mm, 50 * mm, 38 * mm, 38 * mm, 32 * mm], style=TableStyle([
                    ("FONTSIZE", (0, 0), (-1, -1), 9), ("GRID", (0, 0), (-1, -1), 0.3, colors.lightgrey),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2f0")), ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                    ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#fff7e0"))])),
                Spacer(1, 4 * mm),
                para(f"Parts déclarées revenant au propriétaire : <b>{_fcfa(parts)}</b>. Après régularisation de la "
                     f"commission : <b>{_fcfa(parts + total)}</b>, avant déduction des versements déjà effectués."),
                *_recap_amortissement(points[-1], para),
                Spacer(1, 2 * mm), para(RAPPEL, "Note"),
                para("Le détail de chaque compte rendu suit, une page par compte rendu.", "Note")]
    for p in points:
        elements += [PageBreak(), *_elements(p, styles)]
    tampon, doc = _document("Comptes rendus - proposition de correction de la commission")
    doc.build(elements)
    return tampon.getvalue()

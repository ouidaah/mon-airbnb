"""Régularisation de la commission : bénéfice des comptes rendus diminué du loyer et des charges locatives.

Pour chaque compte rendu, le loyer et les charges locatives des jours de sa période sont déduits du bénéfice déclaré :
le loyer se compte au mois (montant de la quittance divisé par le nombre de mois qu'elle couvre), un mois comptant
30 jours, comme le propriétaire le paie et l'explique à la conciergerie. Le loyer antérieur à la date fixée au contrat
(rent_counted_from) fait partie de l'investissement et n'est pas déduit. La commission est recalculée au taux du
contrat, arrondie à l'unité inférieure comme le fait la conciergerie, et nulle si le bénéfice devient négatif. Le
report des déficits n'étant pas prévu au contrat, il n'est pas appliqué : la variante avec report est seulement
affichée.
"""

from datetime import date, timedelta
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.calculs import controler_compte_rendu
from app.models import ConciergeStatement, Expense, ExpenseCategory
from app.services.contrat import conditions_applicables

CLES_LOYER = ("loyer", "charges_locatives")


def _loyers(db: Session) -> list[Expense]:
    categories = {c.id for c in db.scalars(select(ExpenseCategory).where(ExpenseCategory.system_key.in_(CLES_LOYER)))}
    return list(db.scalars(select(Expense).where(Expense.status != "annule", Expense.currency == "XOF",
                                                 Expense.category_id.in_(categories))))


def _couverture(e: Expense) -> tuple[date, date]:
    return e.service_period_start or e.expense_date, e.service_period_end or e.expense_date


def mensuel(e: Expense) -> Decimal:
    """Montant mensuel d'une quittance : un trimestre payé d'avance se divise par 3."""
    d0, d1 = _couverture(e)
    return e.amount_total / ((d1.year - d0.year) * 12 + d1.month - d0.month + 1)


def jours_couverts(e: Expense, debut: date, fin: date) -> int:
    """Jours de [debut, fin[ couverts par la quittance."""
    d0, d1 = _couverture(e)
    return max((min(fin - timedelta(days=1), d1) - max(debut, d0)).days + 1, 0)


def _part(e: Expense, debut: date, fin: date) -> Decimal:
    """Part d'une quittance tombant dans [debut, fin[ : montant mensuel ÷ 30 par jour couvert."""
    return mensuel(e) * jours_couverts(e, debut, fin) / 30


def debut_loyer(conditions, s: ConciergeStatement) -> date:
    """Premier jour de la période dont le loyer est déduit : avant rent_counted_from, il est dans l'investissement."""
    return max(s.period_start, conditions.rent_counted_from or s.period_start)


def regularisation(db: Session) -> dict:
    loyers = _loyers(db)
    lignes, report = [], Decimal(0)
    totaux = {k: Decimal(0) for k in ("benefice", "loyer", "apres_loyer", "commission_prise", "commission_recalculee",
                                      "ecart", "commission_avec_report")}
    for s in db.scalars(select(ConciergeStatement).order_by(ConciergeStatement.number)):
        conditions = conditions_applicables(db, s.period_start)
        if conditions is None or not conditions.rent_deducted:
            continue
        benefice = s.declared_profit
        if benefice is None:  # sinon, bénéfice recalculé à partir des lignes du compte rendu
            benefice = controler_compte_rendu(
                [ligne.amount_as_written for ligne in s.lines if ligne.kind == "sejour"],
                [ligne.amount_as_written or Decimal(0) for ligne in s.lines if ligne.kind == "charge"],
                s.commission_rate).benefice
        prise = s.declared_commission if s.declared_commission is not None else \
            (max(benefice, Decimal(0)) * s.commission_rate).quantize(Decimal(1), ROUND_FLOOR)
        debut = debut_loyer(conditions, s)
        loyer = sum((_part(e, debut, s.period_end) for e in loyers), Decimal(0)).quantize(Decimal(1), ROUND_HALF_UP)
        apres = benefice - loyer
        recalculee = (max(apres, Decimal(0)) * s.commission_rate).quantize(Decimal(1), ROUND_FLOOR)
        base_report = apres + report
        avec_report = (max(base_report, Decimal(0)) * s.commission_rate).quantize(Decimal(1), ROUND_FLOOR)
        report = min(base_report, Decimal(0))
        ligne = {"numero": s.number, "statement_id": s.id, "periode_debut": s.period_start.isoformat(),
                 "periode_fin": s.period_end.isoformat(),
                 "loyer_debut": min(debut, s.period_end).isoformat(), "taux": str(s.commission_rate),
                 "benefice": benefice,
                 "loyer": loyer, "apres_loyer": apres, "commission_prise": prise,
                 "commission_recalculee": recalculee, "ecart": prise - recalculee,
                 "commission_avec_report": avec_report}
        for cle in totaux:
            totaux[cle] += ligne[cle]
        lignes.append(ligne)
    periodes = [(date.fromisoformat(ligne["loyer_debut"]), date.fromisoformat(ligne["periode_fin"]))
                for ligne in lignes]
    borne = periodes[0][0] if periodes else date.min  # le loyer antérieur fait partie de l'investissement
    hors = sum((mensuel(e) * (jours_couverts(e, borne, date.max) - sum(jours_couverts(e, d, f) for d, f in periodes))
                / 30 for e in loyers), Decimal(0))
    en_texte = lambda valeurs: {k: str(v) if isinstance(v, Decimal) else v for k, v in valeurs.items()}  # noqa: E731
    return {
        "applicable": bool(lignes),
        "lignes": [en_texte(ligne) for ligne in lignes],
        "totaux": en_texte({**totaux,
                            "ecart_avec_report": totaux["commission_prise"] - totaux["commission_avec_report"]}),
        "loyer_hors_periodes": str(hors.quantize(Decimal(1), ROUND_HALF_UP)),
        "methode": "Loyer et charges locatives déduits du bénéfice de chaque compte rendu : montant mensuel des "
                   "quittances, un mois comptant 30 jours ; commission au taux du contrat, nulle si le bénéfice "
                   "devient négatif ; sans report des déficits (non prévu au contrat).",
    }

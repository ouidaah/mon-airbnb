"""Régularisation de la commission selon la méthode validée avec la conciergerie (21/11/2026) : le loyer d'abord.

Le loyer se compte en mois entiers, jamais au prorata des jours : chaque mois est dû le 5 (JOUR_ECHEANCE) et se
rattache au compte rendu (« point ») dont la période contient cette échéance, c'est-à-dire après la fin du point
précédent et au plus tard à la fin de celui-ci. Les loyers antérieurs à la date fixée au contrat (rent_counted_from)
font partie de l'investissement et ne sont pas comptés.

Pour chaque point, les entrées nettes des dépenses hors loyer (le bénéfice déclaré) remboursent d'abord le loyer à
payer : le reste d'avant plus les mois échus. Ce qui manque est reporté sur le point suivant, et aucune commission
n'est due tant que le loyer n'est pas payé. La commission, au taux du contrat et arrondie à l'unité inférieure comme
le fait la conciergerie, ne porte que sur ce qui reste après le loyer (services/domain : chainer_loyer).
"""

import calendar
from datetime import date
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.calculs import chainer_loyer, controler_compte_rendu
from app.models import ConciergeStatement, Expense, ExpenseCategory
from app.services.contrat import conditions_applicables

CLES_LOYER = ("loyer", "charges_locatives")
JOUR_ECHEANCE = 5  # le loyer est payé le 5 de chaque mois


def _loyers(db: Session) -> list[Expense]:
    categories = {c.id for c in db.scalars(select(ExpenseCategory).where(ExpenseCategory.system_key.in_(CLES_LOYER)))}
    return list(db.scalars(select(Expense).where(Expense.status != "annule", Expense.currency == "XOF",
                                                 Expense.category_id.in_(categories))))


def _couverture(e: Expense) -> tuple[date, date]:
    return e.service_period_start or e.expense_date, e.service_period_end or e.expense_date


def echeances(e: Expense, jour: int = JOUR_ECHEANCE) -> list[date]:
    """Échéances d'une quittance : le `jour` de chaque mois de la période payée (un trimestre en compte trois).

    Une quittance sans échéance dans sa période (un seul jour, différent du `jour`) compte pour un mois, à sa date.
    """
    d0, d1 = _couverture(e)
    dates, annee, mois = [], d0.year, d0.month
    while (annee, mois) <= (d1.year, d1.month):
        echeance = date(annee, mois, min(jour, calendar.monthrange(annee, mois)[1]))
        if d0 <= echeance <= d1:
            dates.append(echeance)
        annee, mois = (annee + 1, 1) if mois == 12 else (annee, mois + 1)
    return dates or [d0]


def echeancier(loyers: list[Expense]) -> dict[date, Decimal]:
    """Montant du loyer et des charges locatives dû à chaque échéance : la quittance divisée par ses mois."""
    calendrier: dict[date, Decimal] = {}
    for e in loyers:
        dates = echeances(e)
        montant = -e.amount_total if e.is_credit_note else e.amount_total  # un avoir vient en déduction
        for echeance in dates:
            calendrier[echeance] = calendrier.get(echeance, Decimal(0)) + montant / len(dates)
    return calendrier


def _arrondi(montant: Decimal) -> Decimal:
    return montant.quantize(Decimal(1), ROUND_HALF_UP)


def regularisation(db: Session) -> dict:
    calendrier = echeancier(_loyers(db))
    entrees, rattachees, depuis_min, fin_precedente = [], set(), None, None
    for s in db.scalars(select(ConciergeStatement).order_by(ConciergeStatement.number)):
        debut_fenetre, fin_precedente = fin_precedente, max(fin_precedente or s.period_end, s.period_end)
        conditions = conditions_applicables(db, s.period_start)
        if conditions is None or not conditions.rent_deducted:
            continue
        depuis = conditions.rent_counted_from
        if depuis is not None:
            depuis_min = depuis if depuis_min is None else min(depuis_min, depuis)
        dates = sorted(d for d in calendrier if (debut_fenetre is None or d > debut_fenetre) and d <= s.period_end
                       and (depuis is None or d >= depuis))
        rattachees.update(dates)
        benefice = s.declared_profit
        if benefice is None:  # sinon, bénéfice recalculé à partir des lignes du compte rendu
            benefice = controler_compte_rendu(
                [ligne.amount_as_written for ligne in s.lines if ligne.kind == "sejour"],
                [ligne.amount_as_written or Decimal(0) for ligne in s.lines if ligne.kind == "charge"],
                s.commission_rate).benefice
        prise = s.declared_commission if s.declared_commission is not None else \
            (max(benefice, Decimal(0)) * s.commission_rate).quantize(Decimal(1), ROUND_FLOOR)
        du = _arrondi(sum((calendrier[d] for d in dates), Decimal(0)))
        entrees.append((s, dates, prise, (s.number, benefice, du, s.commission_rate)))

    chaine = chainer_loyer([e[3] for e in entrees])
    lignes = []
    totaux = {k: Decimal(0) for k in ("benefice", "loyer_du", "loyer", "apres_loyer", "commission_prise",
                                      "commission_recalculee", "ecart")}
    for (s, dates, prise, _), p in zip(entrees, chaine, strict=True):
        ligne = {"numero": s.number, "statement_id": s.id, "periode_debut": s.period_start.isoformat(),
                 "periode_fin": s.period_end.isoformat(), "taux": str(s.commission_rate),
                 "echeances": [{"date": d.isoformat(), "montant": str(_arrondi(calendrier[d]))} for d in dates],
                 "benefice": p.disponible, "reste_avant": p.reste_avant, "loyer_du": p.loyer_du,
                 "a_payer": p.a_payer, "loyer": p.paye, "reste": p.reste,
                 "apres_loyer": p.apres_loyer, "commission_prise": prise, "commission_recalculee": p.commission,
                 "ecart": prise - p.commission}
        for cle in totaux:
            totaux[cle] += ligne[cle]
        lignes.append(ligne)
    hors = sum((m for d, m in calendrier.items() if d not in rattachees and d >= (depuis_min or date.min)), Decimal(0))
    en_texte = lambda valeurs: {k: str(v) if isinstance(v, Decimal) else v for k, v in valeurs.items()}  # noqa: E731
    return {
        "applicable": bool(lignes),
        "lignes": [en_texte(ligne) for ligne in lignes],
        "totaux": en_texte(totaux),
        "reste_a_reporter": str(chaine[-1].reste) if chaine else "0",
        "loyer_hors_periodes": str(_arrondi(hors)),
        "methode": "Le loyer et les charges locatives se comptent en mois entiers, dus le 5 de chaque mois, sans "
                   "prorata. Les entrées (nettes des dépenses) les remboursent en premier ; ce qui manque est reporté "
                   "au point suivant et aucune commission n'est due tant que le loyer n'est pas payé. La commission, "
                   "au taux du contrat et arrondie à l'unité inférieure, porte sur ce qui reste ensuite.",
    }

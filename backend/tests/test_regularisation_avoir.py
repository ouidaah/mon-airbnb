"""Audit F06 : un avoir sur le loyer se déduit de l'échéancier au lieu de s'y ajouter."""

from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace

from app.services.regularisation import echeancier


def _quittance(montant, avoir=False):
    return SimpleNamespace(amount_total=D(montant), is_credit_note=avoir, expense_date=date(2026, 7, 5),
                           service_period_start=date(2026, 7, 1), service_period_end=date(2026, 9, 30))


def test_l_avoir_reduit_chaque_echeance():
    assert set(echeancier([_quittance(900000)]).values()) == {D(300000)}
    assert set(echeancier([_quittance(900000), _quittance(300000, avoir=True)]).values()) == {D(200000)}

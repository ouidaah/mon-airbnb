"""Équivalent en euros : parité fixe, arrondis, présentation dans le rapport PDF (sans base de données)."""

from decimal import Decimal as D

from app.services.euros import PARITE_EUR, en_euros, texte_euros
from app.services.rapports import _fcfa


def test_parite_fixe_exacte():
    assert PARITE_EUR == D("655.957")
    assert en_euros(655957) == D("1000.00")
    assert en_euros("3221158.00") == D("4910.62")  # solde annoncé et non versé
    assert en_euros(-799841) == D("-1219.35")


def test_textes():
    assert texte_euros("3221158.00") == "4 911 €"
    assert texte_euros(-3997500) == "-6 094 €"
    assert _fcfa("3221158.00") == "3 221 158 FCFA (4 911 €)"

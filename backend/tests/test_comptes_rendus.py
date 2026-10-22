"""Non-régression sur l'historique réel : comptes rendus KEVIN GROUP n°1 à 10 (docs/09).

L'application doit retrouver seule chaque total et chaque écart relevés lors de l'audit.
"""

import json
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest

from app.domain.calculs import Sejour, controler_compte_rendu, nuits, occupation_du_mois, tronquer

DONNEES = json.loads((Path(__file__).parent / "data" / "comptes_rendus_kevin_group.json").read_text("utf-8"))
TAUX = D(DONNEES["taux_commission"])
CRS = DONNEES["comptes_rendus"]


def _controle(cr, charges_supplementaires=()):
    return controler_compte_rendu(
        [D(s[4]) for s in cr["sejours"]],
        [D(c[1]) for c in [*cr["charges"], *charges_supplementaires]],
        TAUX,
    )


def _sejours():
    return [Sejour(date.fromisoformat(s[2]), date.fromisoformat(s[3])) for cr in CRS for s in cr["sejours"]]


@pytest.mark.parametrize("cr", CRS, ids=lambda cr: f"CR{cr['numero']}")
def test_benefice_et_commission_de_chaque_compte_rendu(cr):
    controle = _controle(cr)
    assert controle.benefice == D(cr["declare"]["benefice"])
    # La conciergerie arrondit la commission à l'unité inférieure (constaté sur les 10 comptes rendus)
    assert tronquer(controle.commission_theorique) == D(cr["declare"]["commission"])
    assert abs(controle.part_proprietaire_theorique - D(cr["declare"]["part"])) <= 1


def test_compte_rendu_1_deux_versions():
    cr1 = CRS[0]
    pdf = _controle(cr1, cr1["variante_pdf"]["charges_supplementaires"])
    assert pdf.benefice == D(cr1["variante_pdf"]["declare"]["benefice"]) == D(422458)
    assert D(361806) - D(337966) == D(23840)


def test_totaux_de_l_historique():
    controles = [_controle(cr) for cr in CRS]
    assert sum(c.chiffre_affaires for c in controles) == D(4679389)
    assert sum(c.charges for c in controles) == D(652943)
    assert sum(D(cr["declare"]["commission"]) for cr in CRS) == D(805287)
    assert sum(D(cr["declare"]["part"]) for cr in CRS) == D(3221158)  # solde dû, rien n'ayant été reçu


def test_lignes_cumulees_fausses_detectees():
    ca_cumule = benefice_cumule = D(0)
    ecarts = {}
    for cr in CRS:
        ca_cumule += _controle(cr).chiffre_affaires
        benefice_cumule += D(cr["declare"]["part"])
        d = cr["declare"]
        if D(d["ca_cumule"]) != ca_cumule:
            ecarts[(cr["numero"], "ca")] = D(d["ca_cumule"]) - ca_cumule
        if abs(D(d["benefice_cumule"]) - benefice_cumule) > 1:
            ecarts[(cr["numero"], "benefice")] = D(d["benefice_cumule"]) - benefice_cumule
    assert ecarts == {(10, "ca"): D(-428033), (10, "benefice"): D(434850)}


def test_reste_a_amortir_du_compte_rendu_9():
    d = CRS[8]["declare"]
    assert D(DONNEES["valeur_appartement"]) - D(d["benefice_cumule"]) == D(8079763) != D(d["reste_a_amortir"])


def test_aucun_chevauchement_apres_correction_des_dates():
    sejours = sorted(_sejours(), key=lambda s: s.arrivee)
    for precedent, suivant in zip(sejours, sejours[1:], strict=False):
        assert suivant.arrivee >= precedent.depart, (precedent, suivant)


def test_occupation_globale():
    sejours = _sejours()
    assert sum(nuits(s.arrivee, s.depart) for s in sejours) == 201
    assert len(sejours) == 23


@pytest.mark.parametrize("annee,mois,occupees,taux", [
    (2025, 10, 19, D("61.3")), (2026, 1, 25, D("80.6")), (2026, 5, 8, D("25.8")), (2026, 8, 30, D("96.8")),
])
def test_occupation_mensuelle(annee, mois, occupees, taux):
    occ = occupation_du_mois(annee, mois, _sejours())
    assert (occ.nuits_occupees, occ.taux) == (occupees, taux)

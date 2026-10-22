"""Exemples chiffrés de docs/02-regles-de-calcul.md, reproduits à l'unité près."""

from datetime import date
from decimal import Decimal as D

import pytest

from app.domain.calculs import (
    Blocage,
    Sejour,
    arrondir,
    controler_compte_rendu,
    nuits,
    nuits_par_mois,
    occupation_du_mois,
    repartir,
    repartir_sejour_par_mois,
)

JANV, FEV = (2026, 1), (2026, 2)
ARRIVEE_A, DEPART_A = date(2026, 1, 29), date(2026, 2, 3)


# --- §2.1 Nuits ---

def test_le_jour_de_depart_n_est_pas_une_nuit():
    assert nuits(ARRIVEE_A, DEPART_A) == 5


def test_sejour_a_cheval_decoupe_sans_double_comptage():
    assert nuits_par_mois(ARRIVEE_A, DEPART_A) == {JANV: 3, FEV: 2}


def test_depart_avant_arrivee_refuse():
    with pytest.raises(ValueError):
        nuits(date(2026, 4, 25), date(2026, 4, 3))  # erreur réelle du compte rendu n°7


# --- §2.4 Répartition sans perte ---

def test_plus_fort_reste_100000_sur_3_nuits():
    assert repartir(D(100000), [1, 1, 1], 0) == [D(33334), D(33333), D(33333)]


@pytest.mark.parametrize("montant", [D(1), D(7), D(100001), D(-4800), D("236.60")])
def test_repartition_toujours_exacte(montant):
    decimales = 2 if montant != montant.to_integral_value() else 0
    assert sum(repartir(montant, [3, 2, 7], decimales)) == montant


def test_float_refuse():
    with pytest.raises(TypeError):
        repartir(0.1, [1], 2)  # type: ignore[arg-type]


def test_decimal_exact():
    assert D("0.1") + D("0.2") == D("0.3")


# --- §2.5 Exemple complet, séjour A ---

@pytest.mark.parametrize("libelle,total,janvier,fevrier", [
    ("hébergement", 150000, 90000, 60000),
    ("ménage voyageur", 10000, 6000, 4000),
    ("frais hôte", -4800, -2880, -1920),
    ("net Airbnb", 155200, 93120, 62080),
    ("commission facturée", 32000, 19200, 12800),
    ("ménage facturé", 12000, 7200, 4800),
])
def test_repartition_sejour_a(libelle, total, janvier, fevrier):
    assert repartir_sejour_par_mois(D(total), ARRIVEE_A, DEPART_A, 0) == {JANV: D(janvier), FEV: D(fevrier)}


def test_net_airbnb_ne_soustrait_pas_deux_fois_les_frais():
    brut = D(150000) + D(10000)
    net = brut - D(4800)
    assert (brut, net) == (D(160000), D(155200))


def test_resultat_janvier():
    produits = repartir_sejour_par_mois(D(155200), ARRIVEE_A, DEPART_A, 0)[JANV]
    commission = repartir_sejour_par_mois(D(32000), ARRIVEE_A, DEPART_A, 0)[JANV]
    menage = repartir_sejour_par_mois(D(12000), ARRIVEE_A, DEPART_A, 0)[JANV]
    electricite, internet, climatiseur_investissement = D(25000), D(20000), D(350000)
    resultat = produits - commission - menage - electricite - internet
    assert resultat == D(21720)
    tresorerie = D(155200) - electricite - internet - climatiseur_investissement
    assert tresorerie == D(-239800)


def test_scenario_2_reversement_attendu():
    assert D(155200) - D(32000) - D(12000) == D(111200)


def test_controle_commission_contrat_exemple():
    theorique = D(155200) * D("0.20")
    assert theorique == D(31040)
    assert D(32000) - theorique == D(960)


def test_variante_devise_parite_fixe():
    assert arrondir(D(155200) / D("655.957"), 2) == D("236.60")


# --- §2.6 Occupation, février 2026 ---

def test_occupation_fevrier_2026():
    occ = occupation_du_mois(
        2026, 2,
        sejours=[Sejour(ARRIVEE_A, DEPART_A), Sejour(date(2026, 2, 10), date(2026, 2, 17)),
                 Sejour(date(2026, 2, 25), date(2026, 2, 27), annule=True)],
        blocages=[Blocage(date(2026, 2, 20), date(2026, 2, 25))],
    )
    assert (occ.nuits_calendaires, occ.nuits_bloquees, occ.nuits_reservables, occ.nuits_occupees) == (28, 5, 23, 9)
    assert occ.taux == D("39.1")
    assert occ.nuits_bloquees_et_occupees == 0


def test_nuit_bloquee_et_occupee_compte_occupee_et_signalee():
    occ = occupation_du_mois(2026, 2, sejours=[Sejour(date(2026, 2, 1), date(2026, 2, 3))],
                             blocages=[Blocage(date(2026, 2, 2), date(2026, 2, 4))])
    assert (occ.nuits_occupees, occ.nuits_bloquees, occ.nuits_bloquees_et_occupees) == (2, 1, 1)


def test_hors_commercialisation_exclu_et_non_calculable():
    occ = occupation_du_mois(2025, 9, sejours=[], debut_commercialisation=date(2025, 10, 6))
    assert occ.nuits_reservables == 0
    assert occ.taux is None


def test_compte_rendu_sans_benefice_ne_donne_pas_de_commission():
    controle = controler_compte_rendu([D(10000)], [D(15000)], D("0.20"))
    assert (controle.benefice, controle.commission_theorique) == (D(-5000), D(0))

"""Exemples chiffrés de docs/02-regles-de-calcul.md, reproduits à l'unité près."""

from datetime import date
from decimal import Decimal as D

import pytest

from app.domain.calculs import (
    Blocage,
    Sejour,
    arrondir,
    chainer_loyer,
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


# --- Remboursement du loyer : les 12 points validés avec la conciergerie (16/12/2026) ---

# (numéro, entrées, dépenses hors loyer, loyers échus dans le point)
POINTS_VALIDES = [
    (1, 506315, 54057, 337500), (2, 925540, 65879, 675000), (3, 406650, 71600, 337500),
    (4, 356934, 126712, 337500), (5, 345000, 41600, 337500), (6, 480000, 39200, 337500),
    (7, 169674, 47636, 337500), (8, 465580, 49800, 337500), (9, 1023696, 156459, 675000),
    (10, 480595, 52816, 337500), (11, 350851, 52355, 337500), (12, 314354, 64400, 337500),
]
# (à payer, payé, reste reporté, commission) par point
ATTENDU = [
    (337500, 337500, 0, 22951), (675000, 675000, 0, 36932), (337500, 335050, 2450, 0),
    (339950, 230222, 109728, 0), (447228, 303400, 143828, 0), (481328, 440800, 40528, 0),
    (378028, 122038, 255990, 0), (593490, 415780, 177710, 0), (852710, 852710, 0, 2905),
    (337500, 337500, 0, 18055), (337500, 298496, 39004, 0), (376504, 249954, 126550, 0),
]


def _chaine():
    return chainer_loyer([(n, D(e - d), D(du), D("0.20")) for n, e, d, du in POINTS_VALIDES])


def test_chaine_loyer_reproduit_les_douze_points_valides():
    points = _chaine()
    assert [(p.a_payer, p.paye, p.reste, p.commission) for p in points] == [tuple(map(D, a)) for a in ATTENDU]


def test_le_reste_d_un_point_est_ajoute_au_suivant():
    points = _chaine()
    assert all(suivant.reste_avant == precedent.reste for precedent, suivant in zip(points, points[1:], strict=False))
    assert (points[3].reste_avant, points[11].reste_avant) == (D(2450), D(39004))  # points 4 et 12


def test_aucune_commission_tant_que_le_loyer_n_est_pas_paye():
    assert all(p.commission == 0 for p in _chaine() if p.reste > 0)


def test_bilan_au_point_12():
    points = _chaine()
    assert sum(p.loyer_du for p in points) == D(4725000)  # 14 mois de novembre 2025 à décembre 2026
    assert sum(p.paye for p in points) == D(4598450)
    assert points[-1].reste == D(126550)  # à reporter au point 13
    assert sum(p.commission for p in points) == D(80843)  # points 1 à 11 : 22 951 + 36 932 + 2 905 + 18 055
    # chaque franc des entrées est soit un loyer remboursé, soit une charge, soit une commission, soit une part
    assert sum(p.paye for p in points) + sum(p.reste for p in points[-1:]) == sum(p.loyer_du for p in points)


def test_benefice_negatif_ne_rembourse_rien_et_n_est_pas_reporte():
    a, b = chainer_loyer([(1, D(-5000), D(337500), D("0.20")), (2, D(400000), D(337500), D("0.20"))])
    assert (a.paye, a.reste, a.commission, a.apres_loyer) == (D(0), D(337500), D(0), D(-5000))
    assert (b.a_payer, b.paye, b.reste) == (D(675000), D(400000), D(275000))  # le déficit de 5 000 n'est pas reporté


def test_commission_arrondie_a_l_unite_inferieure():
    (p,) = chainer_loyer([(1, D(1000), D(0), D("0.20"))])
    assert p.commission == D(200)
    (p,) = chainer_loyer([(1, D(1003), D(0), D("0.20"))])
    assert p.commission == D(200)  # 200,6 tronqué, pas arrondi à 201


def test_montant_en_float_refuse():
    with pytest.raises(TypeError):
        chainer_loyer([(1, 1000.5, D(0), D("0.20"))])

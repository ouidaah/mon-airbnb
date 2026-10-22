"""Moteur mensuel du tableau de bord (Sprint 2), sur l'exemple chiffré de docs/02 §2.5."""

from datetime import date
from decimal import Decimal as D

from app.domain.tableau import DepenseT, SejourT, VersementT, calculer, mois_entre, rattacher_depense

JANV, FEV = (2026, 1), (2026, 2)
SEJOUR_A = (date(2026, 1, 29), date(2026, 2, 3))


def _depense(montant, nature="exploitation", cle="divers", **champs):
    valeurs = dict(montant=D(montant), nature=nature, cle_categorie=cle, nom_categorie=cle,
                   date_depense=date(2026, 1, 5), date_paiement=None, debut_periode=None, fin_periode=None,
                   sejour=None, payee_par_proprietaire=True)
    return DepenseT(**{**valeurs, **champs})


def _exemple():
    sejours = [SejourT(*SEJOUR_A, False, (("hebergement", D(150000)), ("menage_voyageur", D(10000)),
                                          ("frais_service_hote", D(-4800))))]
    depenses = [
        _depense(32000, cle="commission_conciergerie", sejour=SEJOUR_A, date_paiement=date(2026, 2, 10)),
        _depense(12000, cle="menage", sejour=SEJOUR_A, date_paiement=date(2026, 2, 10)),
        _depense(25000, cle="electricite", debut_periode=date(2026, 1, 1), fin_periode=date(2026, 1, 31),
                 date_paiement=date(2026, 1, 20)),
        _depense(20000, cle="internet", date_paiement=date(2026, 1, 5)),
        _depense(350000, nature="investissement", cle="equipements", date_paiement=date(2026, 1, 15)),
    ]
    return calculer(mois_entre(JANV, FEV), sejours, depenses, [VersementT(date(2026, 1, 31), D(155200))])


def test_resultat_et_tresorerie_de_janvier():
    janvier = _exemple()[JANV]
    assert janvier.revenu_net == D(93120)
    assert janvier.revenu_brut == D(96000)  # 90 000 + 6 000 : brut et net ne s'additionnent jamais
    assert janvier.charges_exploitation == D(19200 + 7200 + 25000 + 20000)
    assert janvier.resultat == D(21720)
    assert janvier.investissements == D(350000)  # hors résultat
    assert janvier.tresorerie == D(-239800)


def test_fevrier_et_conservation_des_montants():
    calc = _exemple()
    assert calc[FEV].revenu_net == D(62080)
    assert calc[FEV].tresorerie == D(-44000)  # commission et ménage payés le 10/02
    assert calc[JANV].revenu_net + calc[FEV].revenu_net == D(155200)
    assert calc[JANV].nuits_occupees + calc[FEV].nuits_occupees == 5
    assert (calc[JANV].sejours_arrives, calc[FEV].sejours_arrives) == (1, 0)


def test_rattachement_d_une_charge_sur_periode_incluse():
    # Compte rendu du 06/10 au 05/11 : période couverte du 06/10 au 04/11 incluse = 26 + 4 jours
    parts = rattacher_depense(_depense(30000, debut_periode=date(2025, 10, 6), fin_periode=date(2025, 11, 4)))
    assert parts == {(2025, 10): D(26000), (2025, 11): D(4000)}


def test_couverture_et_mise_en_location():
    calc = calculer(mois_entre((2025, 9), (2025, 11)), [], [], [], [(date(2025, 10, 6), date(2025, 11, 5))],
                    debut_commercialisation=date(2025, 10, 6))
    assert [calc[m].couverture for m in sorted(calc)] == ["complet", "complet", "partiel"]
    assert calc[(2025, 9)].nuits_reservables == 0  # avant la mise en location
    assert calc[(2025, 10)].nuits_reservables == 26

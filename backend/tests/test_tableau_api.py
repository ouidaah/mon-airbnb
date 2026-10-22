"""Critères d'acceptation du Sprint 2 sur l'historique réel (10 comptes rendus)."""

from decimal import Decimal as D

from tests.conftest import besoin_db
from tests.test_api_metier import _importer

pytestmark = besoin_db


def _valeurs(reponse):
    return {i["cle"]: i for i in reponse["indicateurs"]}


def test_totaux_de_l_historique(connecte, db_vide):
    _importer(db_vide)
    tableau = connecte.get("/api/tableau-de-bord", params={"debut": "2025-10", "fin": "2026-09"}).json()
    v = _valeurs(tableau)
    assert D(v["revenu_net"]["valeur"]) == D(4679389)
    assert D(v["depenses"]["valeur"]) == D(623943)  # 652 943 − 29 000 d'équipements
    assert D(v["investissements"]["valeur"]) == D(29000)  # ventilateur + poubelle, hors résultat
    assert D(v["commission"]["valeur"]) == D(805287)
    assert D(v["resultat"]["valeur"]) == D(3250159)
    assert D(v["versements_recus"]["valeur"]) == D(0)
    assert D(v["tresorerie"]["valeur"]) == D(0)  # tout a été payé par la conciergerie
    assert v["nuits_occupees"]["valeur"] == "195"  # 201 − 6 nuits de septembre (mois sans compte rendu)
    taux_avec_octobre = _valeurs(connecte.get("/api/tableau-de-bord", params={"debut": "2025-10", "fin": "2026-10"})
                                 .json())["taux_occupation"]["valeur"]
    assert taux_avec_octobre == v["taux_occupation"]["valeur"]  # un mois vide de données ne fait pas baisser le taux
    assert v["revenu_brut"]["fiabilite"] == "indisponible" and v["revenu_brut"]["valeur"] is None
    assert v["revenu_net"]["fiabilite"] == "declare"
    assert all(i["definition"] for i in tableau["indicateurs"])


def test_repartition_mensuelle_sans_perte(connecte, db_vide):
    _importer(db_vide)
    mois = connecte.get("/api/tableau-de-bord", params={"debut": "2025-10", "fin": "2026-09"}).json()["mois"]
    assert len(mois) == 12
    for cle, attendu in (("revenu_net", 4679389), ("depenses", 623943), ("commission", 805287),
                         ("resultat", 3250159)):
        assert sum(D(m[cle]) for m in mois) == D(attendu), cle
    par_mois = {m["mois"]: m for m in mois}
    assert par_mois["2025-10"]["couverture"] == "complet"
    assert par_mois["2025-10"]["taux_occupation"] == "73.1"  # 19 nuits sur 26 réservables (location au 06/10)
    assert par_mois["2026-07"]["couverture"] == "partiel"  # 05/07 → 18/07 sans compte rendu
    assert par_mois["2026-09"]["couverture"] == "non_couvert"
    assert par_mois["2026-09"]["taux_occupation"] is None  # données insuffisantes, jamais 0 %


def test_avertissement_et_categories(connecte, db_vide):
    _importer(db_vide)
    tableau = connecte.get("/api/tableau-de-bord", params={"debut": "2025-10", "fin": "2026-09"}).json()
    assert any("2026-09" in a for a in tableau["avertissements"])
    categories = {c["cle"]: D(c["montant"]) for c in tableau["categories"]}
    assert categories["commission_conciergerie"] == D(805287)
    assert sum(categories.values()) == D(652943 + 805287)


def test_commission_generee_et_justificatifs(connecte, db_vide):
    _importer(db_vide)
    # La commission est justifiée par le compte rendu : elle ne gonfle pas la liste des dépenses sans pièce
    assert connecte.get("/api/depenses", params={"sans_justificatif": True}).json()["nombre"] == 50
    nouveau = {"number": 11, "period_start": "2026-09-07", "period_end": "2026-10-07",
               "sejours": [{"source": "airbnb", "check_in": "2026-09-10", "check_out": "2026-09-14",
                            "amount": "100000"}],
               "charges": [{"label": "Entretien", "amount": "20000"}]}
    cr = connecte.post("/api/comptes-rendus", json=nouveau).json()
    depenses = connecte.get("/api/depenses", params={"compte_rendu_id": cr["id"]}).json()["depenses"]
    commission = next(d for d in depenses if d["label"].startswith("Commission"))
    assert commission["amount_total"] == "16000.00"  # recalculée (20 % de 80 000) faute de montant annoncé
    assert (commission["service_period_start"], commission["service_period_end"]) == ("2026-09-07", "2026-10-06")


def test_mois_invalide(connecte):
    assert connecte.get("/api/tableau-de-bord", params={"debut": "2026-13"}).status_code == 422

"""Régularisation de la commission : le loyer d'abord (méthode du 21/11/2026), sur l'historique réel."""

import json
from decimal import Decimal as D

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.anomalies import detecter
from app.services.comptes_rendus import importer_historique
from app.services.reprise import importer_depenses
from tests.conftest import besoin_db
from tests.test_api_metier import _importer

pytestmark = besoin_db
TRIMESTRES = [("2025T4", "2025-10-05", "2025-10-01", "2025-12-31"),
              ("2026T1", "2026-01-05", "2026-01-01", "2026-03-31"),
              ("2026T2", "2026-04-05", "2026-04-01", "2026-06-30"),
              ("2026T3", "2026-07-05", "2026-07-01", "2026-09-30")]
LOYERS = {"depenses": [
    {"cle": f"{nature}-{t}", "categorie": nature, "label": f"{nature} {t}", "expense_date": paye, "payment_date": paye,
     "service_period_start": debut, "service_period_end": fin, "amount_total": montant,
     "status": "a_verifier" if (nature, t) == ("charges_locatives", "2026T3") else "paye"}
    for t, paye, debut, fin in TRIMESTRES for nature, montant in (("loyer", "960000"), ("charges_locatives", "52500"))]}


def _preparer(db_vide, loyer_deduit=True):
    _importer(db_vide)
    with Session(db_vide) as db:
        importer_depenses(db, json.dumps(LOYERS), None)
        db.commit()
    with db_vide.begin() as c:
        c.execute(text("UPDATE contract_terms SET rent_deducted = :v"), {"v": loyer_deduit})


def test_commission_recalculee_loyer_deduit(connecte, db_vide):
    _preparer(db_vide)
    r = connecte.get("/api/conciergerie/regularisation").json()
    t = r["totaux"]
    assert (D(t["commission_prise"]), D(t["commission_recalculee"]), D(t["ecart"])) == (D(805287), D(62789), D(742498))
    # Mois entiers dus le 5, sans prorata : les entrées remboursent le loyer d'abord, le manque est reporté
    assert (D(t["loyer_du"]), D(t["loyer"]), D(r["reste_a_reporter"])) == (D(3712500), D(3712500), D(0))
    lignes = {ligne["numero"]: ligne for ligne in r["lignes"]}
    assert [D(lignes[1][k]) for k in ("loyer_du", "loyer", "reste")] == [D(675000), D(452258), D(222742)]  # oct. + nov.
    ordonnees = r["lignes"]
    paires = zip(ordonnees, ordonnees[1:], strict=False)
    assert all(D(suivant["reste_avant"]) == D(precedent["reste"]) for precedent, suivant in paires)
    assert all(D(ligne["a_payer"]) == D(ligne["reste_avant"]) + D(ligne["loyer_du"]) for ligne in ordonnees)
    # Aucune commission tant que le loyer n'est pas entièrement payé
    assert all(D(ligne["commission_recalculee"]) == 0 for ligne in ordonnees if D(ligne["reste"]) > 0)
    assert [ligne["numero"] for ligne in ordonnees if D(ligne["commission_recalculee"]) > 0] == [10]
    assert D(r["loyer_hors_periodes"]) == D(337500)  # échéance du 05/09/2026 : pas encore dans un compte rendu


def test_solde_regularise_et_point_a_verifier(connecte, db_vide):
    _preparer(db_vide)
    solde = connecte.get("/api/conciergerie/solde").json()
    assert (D(solde["solde_du_declare"]), D(solde["regularisation_commission"]), D(solde["solde_du_regularise"])) == (
        D(3221158), D(742498), D(3963656))
    with Session(db_vide) as db:
        detecter(db)
        db.commit()
    point = next(a for a in connecte.get("/api/anomalies").json() if a["regle"] == "commission_loyer")
    assert point["gravite"] == "important" and D(point["montant"]) == D(742498)
    assert "fraude" not in point["message"].lower()
    brouillon = connecte.post("/api/anomalies/brouillon", json={"ids": [point["id"]]}).json()
    assert "Commission : déduction du loyer" in brouillon["corps"]


def test_sans_la_precision_rien_n_est_regularise(connecte, db_vide):
    _preparer(db_vide, loyer_deduit=False)
    assert connecte.get("/api/conciergerie/regularisation").json()["applicable"] is False
    assert connecte.get("/api/conciergerie/solde").json()["solde_du_regularise"] is None


def test_mise_a_jour_des_donnees_12_points_valides(connecte, db_vide):
    """Historique + versions d'octobre + points 11 et 12 (n°12 et 13) + loyer d'octobre-décembre 2026."""
    _preparer(db_vide)  # historique d'origine + loyers de 2025T4 à 2026T3
    lire = lambda nom: open(f"tests/data/{nom}", encoding="utf-8").read()  # noqa: E731
    with Session(db_vide) as db:
        importer_historique(db, lire("comptes_rendus_versions_2026-10.json"), mettre_a_jour=True)
        importer_historique(db, lire("comptes_rendus_versions_2026-12.json"))
        importer_depenses(db, lire("loyers_2026T4_a_confirmer.json"), None)
        db.commit()
    with db_vide.begin() as c:
        c.execute(text("UPDATE contract_terms SET rent_deducted = true, rent_counted_from = '2025-11-05',"
                       " investment_value = 10944630"))
    r = connecte.get("/api/conciergerie/regularisation").json()
    t = r["totaux"]
    assert len(r["lignes"]) == 13
    assert (D(t["loyer_du"]), D(t["loyer"]), D(r["reste_a_reporter"])) == (D(4725000), D(4598450), D(126550))
    assert D(t["commission_recalculee"]) == D(80843)
    assert [D(ligne["reste"]) for ligne in r["lignes"][-2:]] == [D(39004), D(126550)]

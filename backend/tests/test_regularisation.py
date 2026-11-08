"""Régularisation de la commission, loyer déduit du bénéfice (précision du 23/10/2026), sur l'historique réel."""

import json
from decimal import Decimal as D

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.anomalies import detecter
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
    assert (D(t["commission_prise"]), D(t["commission_recalculee"]), D(t["ecart"])) == (D(805287), D(209405), D(595882))
    assert D(t["ecart_avec_report"]) == D(683999)  # variante affichée, non retenue (report non prévu au contrat)
    deficitaires = [ligne["numero"] for ligne in r["lignes"] if D(ligne["apres_loyer"]) < 0]
    assert deficitaires == [2, 5, 6, 8]
    assert all(D(ligne["commission_recalculee"]) == 0 for ligne in r["lignes"] if ligne["numero"] in deficitaires)
    loyers = {ligne["numero"]: D(ligne["loyer"]) for ligne in r["lignes"]}
    assert (loyers[1], loyers[4]) == (D(337500), D(292500))  # 30 jours = un mois (337 500), 26 jours = 26/30 de mois
    assert D(r["loyer_hors_periodes"]) == D(630000)


def test_solde_regularise_et_point_a_verifier(connecte, db_vide):
    _preparer(db_vide)
    solde = connecte.get("/api/conciergerie/solde").json()
    assert (D(solde["solde_du_declare"]), D(solde["regularisation_commission"]), D(solde["solde_du_regularise"])) == (
        D(3221158), D(595882), D(3817040))
    with Session(db_vide) as db:
        detecter(db)
        db.commit()
    point = next(a for a in connecte.get("/api/anomalies").json() if a["regle"] == "commission_loyer")
    assert point["gravite"] == "important" and D(point["montant"]) == D(595882)
    assert "fraude" not in point["message"].lower()
    brouillon = connecte.post("/api/anomalies/brouillon", json={"ids": [point["id"]]}).json()
    assert "Commission : déduction du loyer" in brouillon["corps"]


def test_sans_la_precision_rien_n_est_regularise(connecte, db_vide):
    _preparer(db_vide, loyer_deduit=False)
    assert connecte.get("/api/conciergerie/regularisation").json()["applicable"] is False
    assert connecte.get("/api/conciergerie/solde").json()["solde_du_regularise"] is None

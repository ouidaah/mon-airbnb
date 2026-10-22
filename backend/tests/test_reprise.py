"""Reprise d'un lot de dépenses (loyers, mise de départ) et indicateurs d'investissement initial."""

import json
from decimal import Decimal as D

from sqlalchemy.orm import Session

from app.services.reprise import importer_depenses
from tests.conftest import besoin_db
from tests.test_api_metier import PDF, _importer

pytestmark = besoin_db
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64

LOT = {
    "fournisseurs": [{"name": "Gérard Z.", "kind": "bailleur"}],
    "depenses": [
        {"cle": "caution", "categorie": "caution", "fournisseur": "Gérard Z.", "label": "Caution",
         "expense_date": "2025-04-28", "payment_date": "2025-04-28", "amount_total": "960000", "status": "paye",
         "justificatifs": [{"fichier": "caution.jpg", "kind": "recu"}]},
        {"cle": "equipement", "categorie": "equipements", "label": "Équipement", "expense_date": "2025-06-22",
         "payment_date": "2025-06-22", "amount_total": "1500031", "status": "paye", "comments": "Payé 2 286,72 €"},
        {"cle": "loyer-T4", "categorie": "loyer", "fournisseur": "Gérard Z.", "label": "Loyer T4",
         "expense_date": "2025-10-05", "payment_date": "2025-10-05", "service_period_start": "2025-10-01",
         "service_period_end": "2025-12-31", "amount_total": "960000", "status": "paye",
         "justificatifs": [{"fichier": "quittance.pdf", "kind": "recu"}]},
        {"cle": "charges-T4", "categorie": "charges_locatives", "fournisseur": "Gérard Z.", "label": "Charges T4",
         "expense_date": "2025-10-05", "payment_date": "2025-10-05", "service_period_start": "2025-10-01",
         "service_period_end": "2025-12-31", "amount_total": "52500", "status": "paye",
         "justificatifs": [{"fichier": "quittance.pdf", "kind": "recu"}]},
    ],
}


def _reprendre(db_vide, tmp_path):
    (tmp_path / "caution.jpg").write_bytes(JPEG)
    (tmp_path / "quittance.pdf").write_bytes(PDF)
    with Session(db_vide) as db:
        messages = importer_depenses(db, json.dumps(LOT), tmp_path)
        db.commit()
    return messages


def test_reprise_idempotente_avec_justificatifs(connecte, db_vide, tmp_path):
    assert len(_reprendre(db_vide, tmp_path)) == 5  # 1 fournisseur + 4 dépenses
    assert all("déjà repris" in m for m in _reprendre(db_vide, tmp_path))
    depenses = connecte.get("/api/depenses").json()
    assert depenses["nombre"] == 4
    loyer = next(d for d in depenses["depenses"] if d["label"] == "Loyer T4")
    charges = next(d for d in depenses["depenses"] if d["label"] == "Charges T4")
    assert loyer["documents"][0]["id"] == charges["documents"][0]["id"]  # une même quittance, stockée une fois
    assert connecte.get("/api/depenses", params={"sans_justificatif": True}).json()["nombre"] == 1


def test_loyer_resultat_tresorerie_et_investissement(connecte, db_vide, tmp_path):
    _importer(db_vide)
    _reprendre(db_vide, tmp_path)
    tableau = connecte.get("/api/tableau-de-bord", params={"debut": "2025-10", "fin": "2025-12"}).json()
    v = {i["cle"]: D(i["valeur"]) for i in tableau["indicateurs"] if i["valeur"] is not None}
    assert v["loyer"] == D(1012500)
    assert v["resultat_avant_loyer"] - v["resultat"] == D(1012500)
    assert v["tresorerie"] == D(-1012500)  # payé par vous, rien reçu de la conciergerie
    inv = tableau["investissement"]
    # Le loyer payé le 05/10 (veille de l'ouverture) n'est pas un investissement
    assert (D(inv["mise_de_depart"]), D(inv["dont_caution"])) == (D(2460031), D(960000))
    assert inv["pct_recu"] == "0.0"


def test_correction_par_annulation_tracee(connecte, db_vide, tmp_path):
    _reprendre(db_vide, tmp_path)
    correction = {"annulations": [{"cle": "caution", "motif": "Le paiement à l'agence ne contenait pas de caution"}],
                  "depenses": [{"cle": "acquisition-bail", "categorie": "mise_en_location",
                                "label": "Acquisition du bail", "expense_date": "2025-04-28",
                                "payment_date": "2025-04-28", "amount_total": "960000", "status": "paye"}]}
    with Session(db_vide) as db:
        messages = importer_depenses(db, json.dumps(correction), tmp_path)
        db.commit()
    assert messages == ["caution : annulée (Le paiement à l'agence ne contenait pas de caution)",
                        "acquisition-bail : Acquisition du bail — 960000.00 XOF (0 justificatif(s))"]
    caution = next(d for d in connecte.get("/api/depenses").json()["depenses"] if d["label"] == "Caution")
    motif = "Le paiement à l'agence ne contenait pas de caution"
    assert (caution["status"], caution["cancel_reason"]) == ("annule", motif)
    actions = [h["action"] for h in connecte.get(f"/api/depenses/{caution['id']}/historique").json()]
    assert actions == ["depense_reprise_cli", "depense_annulee_cli"]
    with Session(db_vide) as db:  # relancer la correction ne change rien
        assert importer_depenses(db, json.dumps(correction), tmp_path)[0] == "caution : déjà annulée, ignorée"


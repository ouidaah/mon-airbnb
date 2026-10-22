"""Critères d'acceptation du Sprint 5 : contrat paramétré, registre des anomalies, rapport mensuel, points."""

from datetime import date
from decimal import Decimal as D
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services import anomalies, points
from tests.conftest import besoin_db
from tests.test_api_metier import _importer

pytestmark = besoin_db
AIRBNB = (Path(__file__).parent / "data" / "airbnb_reservations_anonymise.csv").read_bytes()
AUJOURD_HUI = date(2026, 10, 22)


def _detecter(db_vide, jour=AUJOURD_HUI):
    with Session(db_vide) as db:
        bilan = anomalies.detecter(db, jour)
        db.commit()
    return bilan


def _empreintes(db_vide, statut=None):
    with db_vide.connect() as c:
        requete = text("SELECT fingerprint FROM anomaly WHERE CAST(:s AS text) IS NULL OR status = :s")
        return set(c.execute(requete, {"s": statut}).scalars())


# --- Contrat paramétré (critère 1) ---

def test_une_nouvelle_condition_ne_s_applique_qu_a_partir_de_sa_date(connecte, db_vide):
    _importer(db_vide)
    assert connecte.get("/api/contrat").json()["versions"][0]["commission_rate"] == "0.2000"
    trop_tot = {"effective_from": "2025-01-01", "commission_rate": "0.15", "report_delay_days": 30,
                "change_reason": "Avenant"}
    assert connecte.post("/api/contrat/conditions", json=trop_tot).status_code == 422  # le passé n'est pas réécrit
    avenant = {**trop_tot, "effective_from": "2026-11-01", "investment_value": "10607130"}
    assert connecte.post("/api/contrat/conditions", json=avenant).status_code == 201
    versions = connecte.get("/api/contrat").json()["versions"]
    assert [(v["effective_from"], v["effective_to"]) for v in versions] == [
        ("2026-11-01", None), ("2025-09-05", "2026-11-01")]
    octobre = connecte.post("/api/comptes-rendus", json={"number": 11, "period_start": "2026-09-19",
                                                         "period_end": "2026-10-19"}).json()
    novembre = connecte.post("/api/comptes-rendus", json={"number": 12, "period_start": "2026-11-05",
                                                          "period_end": "2026-12-05"}).json()
    assert (octobre["commission_rate"], novembre["commission_rate"]) == ("0.2000", "0.1500")
    # Plus aucune valeur contractuelle dans le code : le délai de relance suit le contrat (30 jours désormais)
    with Session(db_vide) as db:
        from app.services.relances import relance_due
        assert relance_due(db, date(2027, 1, 4)) is None  # 05/12 + 30 = 04/01
        assert relance_due(db, date(2027, 1, 5)) is not None


# --- Registre des anomalies (critères 2 à 4) ---

def test_les_anomalies_connues_sont_toutes_detectees(connecte, db_vide):
    _importer(db_vide)
    lot = connecte.post("/api/imports", files={"fichier": ("reservations.csv", AIRBNB, "text/csv")}).json()
    connecte.post(f"/api/imports/{lot['id']}/confirmer")
    reservations = {r["check_in"]: r["id"] for r in connecte.get("/api/reservations").json()}
    _detecter(db_vide)
    empreintes = _empreintes(db_vide)
    attendues = {
        "cr:10:Chiffre d'affaires cumulé", "cr:10:Bénéfice cumulé", "cr:9:Reste à amortir", "cr:1:Reste à amortir",
        f"airbnb:dates_differentes:{reservations['2025-12-09']}",
        f"airbnb:non_declare:{reservations['2026-09-08']}", f"airbnb:non_declare:{reservations['2026-09-16']}",
        "retard:2026-08-19", "solde:conciergerie",
        *{f"justificatifs:cr:{n}" for n in range(1, 11)},
    }
    assert attendues <= empreintes, attendues - empreintes
    with db_vide.connect() as c:
        inhabituelles = set(c.execute(text("SELECT title FROM anomaly WHERE rule_key = 'inhabituelle'")).scalars())
        textes = " ".join(c.execute(text("SELECT title || ' ' || message FROM anomaly")).scalars()).lower()
    assert {"Dépense inhabituelle : Entretien (Ménage)", "Dépense inhabituelle : Isocèl (Internet)"} <= inhabituelles
    assert "fraude" not in textes and "frauduleu" not in textes


def test_detection_rejouable_et_cycle_de_traitement(connecte, db_vide):
    _importer(db_vide)
    assert _detecter(db_vide)["nouvelles"] > 0
    assert _detecter(db_vide)["nouvelles"] == 0  # aucun doublon
    solde = next(a for a in connecte.get("/api/anomalies").json() if a["regle"] == "solde")
    assert connecte.patch(f"/api/anomalies/{solde['id']}", json={"statut": "justifiee"}).status_code == 422
    connecte.patch(f"/api/anomalies/{solde['id']}", json={"statut": "justifiee", "note": "Échéancier convenu"})
    _detecter(db_vide)
    assert "solde:conciergerie" in _empreintes(db_vide, "justifiee")  # données inchangées : reste justifiée
    connecte.post("/api/versements", json={"payout_date": "2026-10-20", "amount": "100000"})
    assert _detecter(db_vide)["rouvertes"] == 1  # le solde a changé : la question se repose
    assert "solde:conciergerie" in _empreintes(db_vide, "ouverte")
    # Le compte rendu manquant est saisi : l'anomalie « retard » se ferme toute seule
    connecte.post("/api/comptes-rendus", json={"number": 11, "period_start": "2026-08-19", "period_end": "2026-09-19"})
    assert _detecter(db_vide)["resolues"] >= 1
    assert "retard:2026-08-19" in _empreintes(db_vide, "close")


def test_doublon_probable(connecte, db_vide):
    categorie = next(c["id"] for c in connecte.get("/api/categories").json() if c["system_key"] == "maintenance")
    depense = {"category_id": categorie, "label": "Plombier", "expense_date": "2026-06-01", "amount_total": "9000"}
    connecte.post("/api/depenses", json=depense)
    connecte.post("/api/depenses", json={**depense, "expense_date": "2026-06-05"})
    connecte.post("/api/depenses", json={**depense, "label": "Électricien", "expense_date": "2026-06-03"})
    _detecter(db_vide)
    with db_vide.connect() as c:
        doublons = c.execute(text("SELECT count(*) FROM anomaly WHERE rule_key = 'doublon'")).scalar()
    assert doublons == 1  # même libellé et montant à 4 jours ; l'électricien n'est pas un doublon


# --- Points à discuter (critère 4, D16) ---

def test_brouillon_neutre_et_envoi_decide_par_le_proprietaire(connecte, db_vide, monkeypatch):
    from app.core import config
    for cle, valeur in {"SMTP_USER": "p@example.org", "SMTP_PASSWORD": "x" * 16,
                        "RELANCE_DESTINATAIRE": "Conciergerie <c@example.org>"}.items():
        monkeypatch.setenv(cle, valeur)
    config.get_settings.cache_clear()
    _importer(db_vide)
    _detecter(db_vide)
    brouillon = connecte.post("/api/anomalies/brouillon", json={}).json()
    assert "Factures des dépenses" in brouillon["corps"] and "50 dépense(s) pour 652 943 FCFA" in brouillon["corps"]
    assert "Compte rendu n°1 : 10 dépense(s)" not in brouillon["corps"]  # regroupées en un seul point
    assert "fraude" not in brouillon["corps"].lower()
    envoyes = []
    monkeypatch.setattr(points, "_envoyer_smtp", envoyes.append)
    reponse = connecte.post("/api/conciergerie/message", json={**brouillon, "objet": brouillon["objet"]})
    assert reponse.status_code == 200 and len(envoyes) == 1
    assert envoyes[0]["To"] == "Conciergerie <c@example.org>"
    statuts = {a["id"]: a["statut"] for a in connecte.get("/api/anomalies").json()}
    assert all(statuts[i] == "en_discussion" for i in brouillon["ids"])
    config.get_settings.cache_clear()


# --- Rapport mensuel (critère 5) ---

def test_rapport_mensuel_conforme_au_tableau_de_bord(connecte, db_vide):
    _importer(db_vide)
    rapport = connecte.get("/api/rapports/mensuel", params={"mois": "2025-10"}).json()
    tableau = connecte.get("/api/tableau-de-bord", params={"debut": "2025-10", "fin": "2025-10"}).json()
    assert rapport["indicateurs"] == tableau["indicateurs"]
    assert rapport["comptes_rendus"] == [1] and "pas un résultat fiscal" in rapport["mention"]
    revenu = next(i for i in rapport["indicateurs"] if i["cle"] == "revenu_net")
    assert D(revenu["valeur"]) > 0
    fichier = connecte.get("/api/rapports/mensuel.pdf", params={"mois": "2025-10"})
    assert fichier.status_code == 200 and fichier.content.startswith(b"%PDF")
    assert "attachment" in fichier.headers["content-disposition"]
    assert connecte.get("/api/rapports/mensuel", params={"mois": "2025-13"}).status_code == 422

"""Critères d'acceptation 5 à 11 du Sprint 1 : comptes rendus, solde, dépenses, réservations, justificatifs."""

from decimal import Decimal as D
from pathlib import Path

from sqlalchemy.orm import Session

from app.services.comptes_rendus import importer_historique
from tests.conftest import besoin_db

pytestmark = besoin_db
HISTORIQUE = (Path(__file__).parent / "data" / "comptes_rendus_kevin_group.json").read_text("utf-8")
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _importer(db_vide):
    with Session(db_vide) as db:
        importer_historique(db, HISTORIQUE)
        db.commit()


def _categorie(client, cle):
    return next(c["id"] for c in client.get("/api/categories").json() if c["system_key"] == cle)


# --- Comptes rendus et solde (critères 5 et 6) ---

def test_reprise_des_dix_comptes_rendus(connecte, db_vide):
    _importer(db_vide)
    comptes = connecte.get("/api/comptes-rendus").json()
    assert len(comptes) == 10
    assert sum(D(c["chiffre_affaires"]) for c in comptes) == D(4679389)
    assert sum(D(c["charges"]) for c in comptes) == D(652943)
    assert sum(D(c["declare"]["owner_amount"]) for c in comptes) == D(3221158)
    assert sum(c["nuits"] for c in comptes) == 201
    cr10 = {e["libelle"]: D(e["ecart"]) for e in comptes[9]["ecarts"]}
    assert cr10 == {"Chiffre d'affaires cumulé": D(-428033), "Bénéfice cumulé": D(434850)}
    cr9 = {e["libelle"]: D(e["ecart"]) for e in comptes[8]["ecarts"]}
    assert cr9 == {"Reste à amortir": D(44000)}
    # Les comptes rendus 2 à 8 sont justes
    assert all(not c["ecarts"] for c in comptes[1:8])


def test_reprise_idempotente(connecte, db_vide):
    _importer(db_vide)
    with Session(db_vide) as db:
        messages = importer_historique(db, HISTORIQUE)
    assert all("déjà présent" in m for m in messages)


def test_charges_classees_et_montant_manquant_signale(connecte, db_vide):
    _importer(db_vide)
    detail = connecte.get(f"/api/comptes-rendus/{connecte.get('/api/comptes-rendus').json()[6]['id']}").json()
    soneb = next(ligne for ligne in detail["lignes"] if ligne["label_as_written"].startswith("Soneb"))
    assert soneb["expense_id"] is None and "non renseigné" in soneb["note"]
    depenses = connecte.get("/api/depenses", params={"compte_rendu_id": detail["id"]}).json()
    categories = {c["id"]: c["system_key"] for c in connecte.get("/api/categories").json()}
    assert {d["label"]: categories[d["category_id"]] for d in depenses["depenses"]} == {
        "Draps et serviettes": "linge", "Entretien": "menage", "Isocèl": "internet",
        "Commission conciergerie – compte rendu n°7": "commission_conciergerie"}


def test_solde_du_par_la_conciergerie(connecte, db_vide):
    _importer(db_vide)
    solde = connecte.get("/api/conciergerie/solde").json()
    assert D(solde["solde_du_declare"]) == D(3221158)
    # Recalcul exact : la conciergerie arrondit la commission à l'unité inférieure, d'où 1,20 FCFA de différence
    assert solde["solde_du_recalcule"] == "3221156.80"
    assert solde["plus_ancienne_part_non_versee"] == "2025-11-05"
    versement = connecte.post("/api/versements", json={"payout_date": "2026-10-25", "amount": "400000",
                                                       "payment_method": "virement"})
    assert versement.status_code == 201
    solde = connecte.get("/api/conciergerie/solde").json()
    assert D(solde["solde_du_declare"]) == D(2821158)
    assert solde["plus_ancienne_part_non_versee"] == "2025-12-05"  # le n°1 (361 806) est couvert, pas le n°2


def test_saisie_d_un_compte_rendu_et_chevauchement(connecte, db_vide):
    _importer(db_vide)
    nouveau = {"number": 11, "period_start": "2026-09-07", "period_end": "2026-10-07",
               "sejours": [{"guest_label": "Z", "source": "airbnb", "check_in": "2026-09-10",
                            "check_out": "2026-09-14", "amount": "100000"}],
               "charges": [{"label": "Entretien", "amount": "20000"}],
               "declare": {"profit": "80000", "commission": "16000", "owner_amount": "64000"}}
    reponse = connecte.post("/api/comptes-rendus", json=nouveau)
    assert reponse.status_code == 201, reponse.text
    assert reponse.json()["ecarts"] == []
    # Un séjour qui chevauche un séjour existant (L., 18/07 → 18/08) est refusé avec un message clair
    nouveau.update(number=12, period_start="2026-10-07", period_end="2026-11-07")
    nouveau["sejours"][0].update(check_in="2026-08-10", check_out="2026-08-12")
    refus = connecte.post("/api/comptes-rendus", json=nouveau)
    assert refus.status_code == 409 and "chevauche" in refus.json()["detail"]
    assert len(connecte.get("/api/comptes-rendus").json()) == 11  # rien n'a été enregistré du n°12


# --- Dépenses (critères 7 et 11) ---

def _nouvelle_depense(client, **champs):
    donnees = {"category_id": _categorie(client, "maintenance"), "label": "Réparation climatiseur",
               "expense_date": "2026-10-20", "amount_total": "35000", **champs}
    return client.post("/api/depenses", json=donnees)


def test_depense_modification_concurrente_et_annulation(connecte):
    depense = _nouvelle_depense(connecte).json()
    modif = {**{k: depense[k] for k in ("category_id", "label", "expense_date", "amount_total")}, "version": 1,
             "amount_total": "36000"}
    assert connecte.patch(f"/api/depenses/{depense['id']}", json=modif).status_code == 200
    conflit = connecte.patch(f"/api/depenses/{depense['id']}", json={**modif, "amount_total": "37000"})
    assert conflit.status_code == 409  # version 1 périmée : pas d'écrasement silencieux
    assert connecte.post(f"/api/depenses/{depense['id']}/annuler", json={"motif": "x"}).status_code == 422
    annulee = connecte.post(f"/api/depenses/{depense['id']}/annuler", json={"motif": "Facture en double"}).json()
    assert (annulee["status"], annulee["cancel_reason"]) == ("annule", "Facture en double")
    liste = connecte.get("/api/depenses").json()
    assert liste["nombre"] == 1 and liste["total_par_devise"] == {}  # visible, mais exclue des totaux
    historique = connecte.get(f"/api/depenses/{depense['id']}/historique").json()
    assert [h["action"] for h in historique] == ["depense_creee", "depense_modifiee", "depense_annulee"]
    assert historique[1]["avant"] == {"amount_total": "35000.00"}
    assert historique[1]["apres"] == {"amount_total": "36000.00"}


def test_montants_exacts_et_devise(connecte):
    assert _nouvelle_depense(connecte, amount_total=35000.5).status_code == 422  # float refusé
    assert _nouvelle_depense(connecte, amount_total="35000.50").status_code == 422  # XOF sans décimale
    assert _nouvelle_depense(connecte, amount_total="35000.50", currency="EUR").status_code == 201
    assert _nouvelle_depense(connecte, amount_excl_tax="30000", tax_amount="4000").status_code == 422  # ≠ 35000
    depense = _nouvelle_depense(connecte, amount_excl_tax="29661", tax_amount="5339").json()
    assert depense["amount_total"] == "35000.00"  # chaîne décimale, jamais un nombre flottant


def test_frais_airbnb_deja_deduits_refuses(connecte):
    reservation = connecte.post("/api/reservations", json={
        "source": "airbnb", "check_in": "2026-11-01", "check_out": "2026-11-04",
        "mouvements": [{"kind": "hebergement", "amount": "90000"},
                       {"kind": "frais_service_hote", "amount": "-2700"}]}).json()
    assert reservation["revenu_net"] == "87300.00"
    refus = _nouvelle_depense(connecte, category_id=_categorie(connecte, "frais_airbnb"),
                              reservation_id=reservation["id"])
    assert refus.status_code == 409 and "deux fois" in refus.json()["detail"]


# --- Réservations (critère 8) ---

def test_non_chevauchement_et_annulation_liberent_les_dates(connecte):
    sejour = {"source": "agence", "check_in": "2026-11-10", "check_out": "2026-11-15", "guest_label": "A"}
    premiere = connecte.post("/api/reservations", json=sejour).json()
    assert premiere["nights"] == 5
    assert connecte.post("/api/reservations", json={**sejour, "check_in": "2026-11-14"}).status_code == 409
    assert connecte.post("/api/reservations", json={**sejour, "check_in": "2026-11-15",
                                                     "check_out": "2026-11-16"}).status_code == 201  # départ libre
    connecte.post(f"/api/reservations/{premiere['id']}/annuler", json={"motif": "Annulée par le voyageur"})
    assert connecte.post("/api/reservations", json={**sejour, "check_in": "2026-11-12",
                                                     "check_out": "2026-11-14"}).status_code == 201


# --- Justificatifs (critères 1 et 9) ---

def test_justificatifs(connecte, client):
    faux = connecte.post("/api/justificatifs", files={"fichier": ("facture.pdf", PNG, "application/pdf")})
    assert faux.status_code == 415  # contenu PNG déguisé en PDF
    assert connecte.post("/api/justificatifs", files={"fichier": ("script.exe", b"MZ\x90\x00", "image/png")}
                         ).status_code == 415
    premier = connecte.post("/api/justificatifs", files={"fichier": ("facture.pdf", PDF, "application/pdf")}).json()
    second = connecte.post("/api/justificatifs", files={"fichier": ("copie.pdf", PDF, "application/pdf")}).json()
    assert (premier["deja_present"], second["deja_present"]) == (False, True)
    assert premier["document"]["id"] == second["document"]["id"]  # stocké une seule fois

    depense = _nouvelle_depense(connecte).json()
    liee = connecte.post(f"/api/depenses/{depense['id']}/justificatifs/{premier['document']['id']}").json()
    assert [d["id"] for d in liee["documents"]] == [premier["document"]["id"]]
    assert connecte.get("/api/depenses", params={"sans_justificatif": True}).json()["nombre"] == 0

    fichier = connecte.get(f"/api/justificatifs/{premier['document']['id']}/fichier")
    assert fichier.status_code == 200 and fichier.content == PDF
    assert fichier.headers["content-security-policy"] == "sandbox"

    connecte.post("/api/auth/logout")
    assert connecte.get(f"/api/justificatifs/{premier['document']['id']}/fichier").status_code == 401


def test_liste_des_depenses_paginee_totaux_sur_l_ensemble(connecte, db_vide):
    for jour in range(1, 8):
        assert _nouvelle_depense(connecte, label=f"Achat {jour}", expense_date=f"2026-03-0{jour}",
                                 amount_total="1000.00").status_code == 201
    premiere = connecte.get("/api/depenses", params={"limite": 3}).json()
    assert premiere["nombre"] == 7 and len(premiere["depenses"]) == 3
    assert premiere["total_par_devise"] == {"XOF": "7000.00"}  # totaux sur les 7, pas sur la page
    assert [d["label"] for d in premiere["depenses"]] == ["Achat 7", "Achat 6", "Achat 5"]
    suite = connecte.get("/api/depenses", params={"limite": 3, "decalage": 6}).json()
    assert [d["label"] for d in suite["depenses"]] == ["Achat 1"]
    assert connecte.get("/api/depenses", params={"limite": 501}).status_code == 422

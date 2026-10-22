"""Critères d'acceptation du Sprint 4 sur l'historique réel (comptes rendus + export Airbnb anonymisé)."""

from decimal import Decimal as D
from pathlib import Path

from tests.conftest import besoin_db
from tests.test_api_metier import _importer

pytestmark = besoin_db
FICHIER = (Path(__file__).parent / "data" / "airbnb_reservations_anonymise.csv").read_bytes()


def _deposer(client, contenu=FICHIER, nom="reservations.csv"):
    return client.post("/api/imports", files={"fichier": (nom, contenu, "text/csv")})


def _importer_airbnb(client):
    lot = _deposer(client).json()
    return client.post(f"/api/imports/{lot['id']}/confirmer").json()


def test_previsualisation_puis_confirmation(connecte, db_vide):
    _importer(db_vide)
    apercu = _deposer(connecte)
    assert apercu.status_code == 201, apercu.text
    lot = apercu.json()
    assert lot["statut"] == "previsualise"
    assert lot["compte"] == {"rapprochee": 11, "dates_differentes": 1, "nouvelle": 2}
    assert len(connecte.get("/api/reservations").json()) == 23  # rien n'est appliqué avant confirmation
    confirme = connecte.post(f"/api/imports/{lot['id']}/confirmer").json()
    assert confirme["statut"] == "confirme"
    assert len(connecte.get("/api/reservations").json()) == 25  # + 2 séjours de septembre non déclarés


def test_reimport_sans_doublon(connecte, db_vide):
    _importer(db_vide)
    _importer_airbnb(connecte)
    second = _deposer(connecte).json()
    assert second["compte"] == {"deja_importee": 14}
    connecte.post(f"/api/imports/{second['id']}/confirmer")
    assert len(connecte.get("/api/reservations").json()) == 25


def test_rapprochement_retrouve_les_constats_du_document_10(connecte, db_vide):
    _importer(db_vide)
    _importer_airbnb(connecte)
    r = connecte.get("/api/rapprochement/airbnb").json()
    s = r["synthese"]
    assert s["ecart_change"]["nombre"] == 11 and D(s["ecart_change"]["ecart_xof"]) == D(-4660)
    assert s["dates_differentes"]["nombre"] == 1 and D(s["dates_differentes"]["ecart_xof"]) == D(59104)
    assert s["non_declare"]["nombre"] == 2 and D(s["non_declare"]["airbnb_equivalent_xof"]) == D(211179)
    ulrich = next(ligne for ligne in r["lignes"] if ligne["statut"] == "dates_differentes")
    assert (ulrich["airbnb_du"], ulrich["airbnb_au"], ulrich["declare_du"], ulrich["declare_au"]) == (
        "2025-12-06", "2025-12-12", "2025-12-09", "2025-12-18")
    assert "absent_airbnb" not in s  # aucun séjour déclaré « Airbnb » n'est absent de l'export


def test_aucun_double_comptage_dans_le_tableau_de_bord(connecte, db_vide):
    _importer(db_vide)
    avant = connecte.get("/api/tableau-de-bord", params={"debut": "2025-10", "fin": "2026-09"}).json()
    _importer_airbnb(connecte)
    apres = connecte.get("/api/tableau-de-bord", params={"debut": "2025-10", "fin": "2026-09"}).json()
    valeur = lambda t, c: next(i["valeur"] for i in t["indicateurs"] if i["cle"] == c)  # noqa: E731
    assert D(valeur(apres, "revenu_net")) == D(valeur(avant, "revenu_net")) == D(4679389)
    # Septembre n'est couvert par aucun compte rendu : exclu des taux, mais ses nuits Airbnb sont comptées dans le mois
    assert valeur(apres, "nuits_occupees") == valeur(avant, "nuits_occupees")
    septembre = lambda t: next(m for m in t["mois"] if m["mois"] == "2026-09")  # noqa: E731
    assert (septembre(avant)["nuits_occupees"], septembre(apres)["nuits_occupees"]) == (6, 14)
    assert septembre(apres)["taux_occupation"] is None
    assert any(a.startswith("2 séjour(s) réservé(s) sur Airbnb sans compte rendu : nuits comptées, revenu")
               and "environ 211 179 FCFA d'après Airbnb, en attente" in a
               for a in apres["avertissements"])


def test_compte_rendu_ulterieur_reprend_le_sejour_importe(connecte, db_vide):
    _importer(db_vide)
    _importer_airbnb(connecte)
    # Le compte rendu n°11 déclare le séjour du 08/09 aux mêmes dates, et celui du 16/09 avec un jour d'écart
    cr = {"number": 11, "period_start": "2026-08-19", "period_end": "2026-09-19",
          "sejours": [{"guest_label": "M", "source": "airbnb", "check_in": "2026-09-08", "check_out": "2026-09-13",
                       "amount": "130600"},
                      {"guest_label": "F", "source": "airbnb", "check_in": "2026-09-16", "check_out": "2026-09-20",
                       "amount": "80250"}]}
    assert connecte.post("/api/comptes-rendus", json=cr).status_code == 201
    assert len(connecte.get("/api/reservations").json()) == 25  # aucun séjour en double
    r = connecte.get("/api/rapprochement/airbnb").json()["synthese"]
    assert "non_declare" not in r
    assert r["dates_differentes"]["nombre"] == 2  # U. (déc. 2025) et F. (16 → 20/09 déclaré, 16 → 19/09 Airbnb)


def test_annulation_d_un_import(connecte, db_vide):
    _importer(db_vide)
    lot = _importer_airbnb(connecte)
    assert connecte.post(f"/api/imports/{lot['id']}/annuler").json()["statut"] == "annule"
    assert len(connecte.get("/api/reservations").json()) == 23
    assert connecte.get("/api/rapprochement/airbnb").json()["lignes"] == []


def test_annulation_refusee_si_un_compte_rendu_s_y_rattache(connecte, db_vide):
    _importer(db_vide)
    lot = _importer_airbnb(connecte)
    connecte.post("/api/comptes-rendus", json={"number": 11, "period_start": "2026-08-19", "period_end": "2026-09-19",
                                               "sejours": [{"source": "airbnb", "check_in": "2026-09-08",
                                                            "check_out": "2026-09-13", "amount": "130600"}]})
    refus = connecte.post(f"/api/imports/{lot['id']}/annuler")
    assert refus.status_code == 409 and "compte rendu" in refus.json()["detail"]


def test_format_inconnu(connecte):
    reponse = _deposer(connecte, b"Date;Montant\n01/01/2026;10\n", "autre.csv")
    assert reponse.status_code == 422 and "non reconnu" in reponse.json()["detail"]

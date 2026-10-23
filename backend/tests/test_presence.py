"""Présence (Sprint 7, D21 à D24) : règles, saisie des captures, rapprochement, points à vérifier, rappels.

Jours repris des deux captures Tapo du 23/10/2026 (septembre : 24 au 30 ; octobre : 1, 2, 3, 5, 6, 17 à 21, 23).
"""

import base64
from datetime import date, timedelta

import pytest
from sqlalchemy.orm import Session

from app import cli
from app.domain.presence import Sejour, periodes, presences_sans_sejour, sejours_sans_detection
from app.models import CalendarBlock, PresenceDay
from app.services import anomalies, presence
from app.services.comptes_rendus import logement
from tests.conftest import besoin_db
from tests.test_api_metier import _importer

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAAB"
                       "JRU5ErkJggg==")
CAPTURE = date(2026, 10, 23)
SEPTEMBRE = [date(2026, 9, j) for j in range(24, 31)]
OCTOBRE = [date(2026, 10, j) for j in (1, 2, 3, 5, 6, 17, 18, 19, 20, 21, 23)]
AUJOURD_HUI = date(2026, 10, 23)


def _observes() -> dict[date, bool]:
    """Ce que donnent les deux captures avec leur couverture par défaut (24/09 → 22/10, plus le 23 coché)."""
    jours = {date(2026, 9, 24) + timedelta(days=i): False for i in range(29)}
    jours.update({j: True for j in SEPTEMBRE + OCTOBRE})
    return jours


# --- Règles (sans base) ------------------------------------------------------------------------------------

def test_periodes_des_captures_du_23_octobre():
    observes = _observes()
    resultat = [(p.debut, p.fin, p.duree, p.nature) for p in periodes({j for j, d in observes.items() if d}, observes)]
    assert resultat == [
        (date(2026, 9, 24), date(2026, 10, 6), 13, "probable"),  # le 04/10, vide, est toléré (D21)
        (date(2026, 10, 17), date(2026, 10, 23), 7, "probable"),  # le 22/10, vide, est toléré
    ]


def test_un_jour_non_observe_interrompt_une_periode():
    observes = {date(2026, 10, 1): True, date(2026, 10, 3): True}  # le 2 n'est pas observé
    assert [p.duree for p in periodes(set(observes), observes)] == [1, 1]


def test_natures():
    observes = {date(2026, 11, 1): True, date(2026, 11, 5): True, date(2026, 11, 6): True}
    assert [p.nature for p in periodes(set(observes), observes)] == ["passage", "possible"]


def test_presence_expliquee_par_un_sejour_ou_un_blocage():
    observes = _observes()
    sejour = Sejour(1, date(2026, 9, 24), date(2026, 10, 6), "S.")  # départ le 06/10 : présence ce jour expliquée
    restant = presences_sans_sejour(observes, [sejour], [(date(2026, 10, 17), date(2026, 10, 24))])
    assert restant == []
    partiel = presences_sans_sejour(observes, [Sejour(1, date(2026, 9, 24), date(2026, 9, 30), "S.")], [])
    assert [(p.debut, p.fin) for p in partiel] == [(date(2026, 10, 1), date(2026, 10, 6)),
                                                    (date(2026, 10, 17), date(2026, 10, 23))]


def test_sejour_sans_detection_seulement_si_entierement_couvert():
    observes = _observes()
    vide = Sejour(2, date(2026, 10, 8), date(2026, 10, 12), "V.")  # du 08 au 12 : aucune détection, tout observé
    hors = Sejour(3, date(2026, 9, 20), date(2026, 9, 23), "H.")  # avant la couverture : jamais signalé
    assert sejours_sans_detection(observes, [vide, hors]) == [vide]


def test_rappels_le_1er_et_le_15():
    assert presence.rappel(date(2026, 11, 1))[0] == "Capture du calendrier de la caméra : octobre 2026"
    assert presence.rappel(date(2026, 11, 15))[0] == "Capture du calendrier de la caméra : novembre 2026"
    assert presence.rappel(date(2027, 1, 1))[0].endswith("décembre 2026")
    assert presence.rappel(date(2026, 11, 2)) is None


def test_couverture_par_defaut():
    assert presence.couverture_par_defaut(date(2026, 9, 1), CAPTURE) == (date(2026, 9, 24), date(2026, 9, 30))
    assert presence.couverture_par_defaut(date(2026, 10, 1), CAPTURE) == (date(2026, 10, 1), date(2026, 10, 22))
    assert presence.couverture_par_defaut(date(2026, 8, 1), CAPTURE) is None  # mois entièrement effacé


# --- Saisie et rapprochement (base de données) -------------------------------------------------------------

def _saisir(client, mois: str, jours: list[date]) -> dict:
    capture = client.post("/api/presence/captures", data={"mois": mois, "pris_le": CAPTURE.isoformat()},
                          files={"fichier": ("tapo.png", PNG, "image/png")})
    assert capture.status_code == 201, capture.text
    c = capture.json()
    reponse = client.post(f"/api/presence/captures/{c['id']}/valider", json={
        "couvert_du": c["couvert_du"], "couvert_au": c["couvert_au"], "jours_detectes": [j.isoformat() for j in jours]})
    assert reponse.status_code == 200, reponse.text
    return reponse.json()


@besoin_db
def test_saisie_des_captures_et_points_a_verifier(connecte, db_vide):
    _importer(db_vide)
    septembre = _saisir(connecte, "2026-09", SEPTEMBRE)
    assert (septembre["couvert_du"], septembre["couvert_au"]) == ("2026-09-24", "2026-09-30")
    _saisir(connecte, "2026-10", OCTOBRE)
    vue = {j["date"]: j["etat"] for j in connecte.get("/api/presence/mois", params={"mois": "2026-09"}).json()["jours"]}
    assert vue["2026-09-10"] == "non_couvert" and vue["2026-09-24"] == "detecte"  # effacé ≠ absent
    synthese = connecte.get("/api/presence/synthese").json()
    assert [(p["debut"], p["fin"]) for p in synthese["presences_sans_sejour"]] == [
        ("2026-09-24", "2026-10-06"), ("2026-10-17", "2026-10-23")]
    with Session(db_vide) as db:
        points = [a for a in anomalies.candidats(db, AUJOURD_HUI) if a.rule_key == "presence"]
    assert [(p.severity, p.title) for p in points] == [
        ("important", "Présence constatée sans séjour déclaré : du 24/09/2026 au 06/10/2026"),
        ("important", "Présence constatée sans séjour déclaré : du 17/10/2026 au 23/10/2026")]
    assert all("fraude" not in (p.title + p.message).lower() for p in points)
    # Séjour en famille bloqué sur Airbnb puis qualifié « usage propriétaire » (D22) : le point disparaît
    with Session(db_vide) as db:
        db.add(CalendarBlock(property_id=logement(db).id, start_date=date(2026, 10, 17), end_date=date(2026, 10, 24),
                             reason="usage_proprietaire"))
        db.commit()
        restants = [a.title for a in anomalies.candidats(db, AUJOURD_HUI) if a.rule_key == "presence"]
    assert restants == ["Présence constatée sans séjour déclaré : du 24/09/2026 au 06/10/2026"]
    # Le calendrier de l'écran Séjours montre la présence
    jours = {j["date"]: j["presence"] for j in connecte.get("/api/calendrier/mois", params={"mois": "2026-10"}).json()
             ["jours"]}
    assert (jours["2026-10-05"], jours["2026-10-04"], jours["2026-10-31"]) == (True, False, None)


@besoin_db
def test_validation_refusee_hors_couverture(connecte, db_vide):
    c = connecte.post("/api/presence/captures", data={"mois": "2026-10", "pris_le": CAPTURE.isoformat()},
                      files={"fichier": ("tapo.png", PNG, "image/png")}).json()
    jusqu_au_jour_meme = connecte.post(f"/api/presence/captures/{c['id']}/valider",
                                       json={"couvert_du": "2026-10-01", "couvert_au": "2026-10-23"})
    assert jusqu_au_jour_meme.status_code == 422 and "veille" in jusqu_au_jour_meme.json()["detail"]
    hors = connecte.post(f"/api/presence/captures/{c['id']}/valider",
                         json={"couvert_du": "2026-10-10", "couvert_au": "2026-10-22",
                               "jours_detectes": ["2026-10-02"]})
    assert hors.status_code == 422 and "02/10/2026" in hors.json()["detail"]
    futur = connecte.post("/api/presence/captures", data={"mois": "2026-11", "pris_le": CAPTURE.isoformat()},
                          files={"fichier": ("tapo.png", PNG, "image/png")})
    assert futur.status_code == 422


@besoin_db
def test_une_seconde_source_nuki_donne_les_memes_periodes(db_vide):
    with Session(db_vide) as db:
        bien = logement(db)
        db.add_all([PresenceDay(property_id=bien.id, source="nuki", day=j, detected=d) for j, d in _observes().items()])
        db.commit()
        s = presence.synthese(db)
    assert [(p["debut"], p["fin"], p["nature"]) for p in s["periodes"]] == [
        ("2026-09-24", "2026-10-06", "probable"), ("2026-10-17", "2026-10-23", "probable")]


@besoin_db
def test_rappel_envoye_au_seul_proprietaire(db_vide, monkeypatch):
    from app.core import config
    monkeypatch.setenv("SMTP_USER", "proprietaire@example.org")
    monkeypatch.setenv("SMTP_PASSWORD", "mot-de-passe-application")
    config.get_settings.cache_clear()
    envoyes = []
    monkeypatch.setattr("app.services.relances._envoyer_smtp", envoyes.append)

    class Le1erNovembre(date):
        @classmethod
        def today(cls):
            return date(2026, 11, 1)
    monkeypatch.setattr("datetime.date", Le1erNovembre)
    try:
        assert cli.main(["rappeler-captures"]) == 0
    finally:
        config.get_settings.cache_clear()
    assert len(envoyes) == 1 and envoyes[0]["To"] == "proprietaire@example.org" and envoyes[0]["Cc"] is None
    assert "octobre 2026" in envoyes[0]["Subject"]


@pytest.mark.parametrize("jour", [date(2026, 11, 2), date(2026, 11, 30)])
def test_pas_de_rappel_les_autres_jours(jour):
    assert presence.rappel(jour) is None

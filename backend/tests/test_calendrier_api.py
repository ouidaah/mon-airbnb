"""Critères d'acceptation du Sprint 3 : lien secret, synchronisation idempotente, blocages, vue mensuelle."""

from pathlib import Path

import pytest
from sqlalchemy import text

from app.services import calendrier
from tests.conftest import besoin_db

pytestmark = besoin_db
ICS = (Path(__file__).parent / "data" / "airbnb_exemple.ics").read_text("utf-8")
LIEN = "https://www.airbnb.fr/calendar/ical/123456789.ics?s=JETON-SECRET-0f9e8d7c6b5a"


@pytest.fixture
def flux(monkeypatch):
    """Remplace le téléchargement par un calendrier contrôlé par le test."""
    contenu = {"ics": ICS, "erreur": None}

    def faux(url):
        assert url == LIEN
        if contenu["erreur"]:
            raise contenu["erreur"]
        return contenu["ics"]

    monkeypatch.setattr(calendrier, "telecharger", faux)
    return contenu


def _derniere(connecte) -> dict:
    return connecte.get("/api/calendrier/synchronisation").json()["derniere"]


def _synchroniser(connecte) -> dict:
    assert connecte.post("/api/calendrier/synchroniser").json() == {"synchronisation": "en_cours"}
    return _derniere(connecte)


@pytest.mark.parametrize("lien", ["http://www.airbnb.fr/calendar/ical/1.ics", "https://airbnb.fr.pirate.com/calendar/ical/1.ics",
                                  "https://www.airbnb.fr/rooms/1", "file:///etc/passwd", "https://169.254.169.254/calendar/ical/x"])
def test_seuls_les_exports_airbnb_en_https_sont_acceptes(connecte, lien):
    assert connecte.put("/api/calendrier/lien", json={"url": lien}).status_code == 422


def test_lien_secret_jamais_expose(connecte, db_vide, flux):
    reponse = connecte.put("/api/calendrier/lien", json={"url": LIEN})
    assert reponse.status_code == 200, reponse.text
    etat = connecte.get("/api/calendrier/synchronisation").json()
    assert etat["lien_masque"] == "https://www.airbnb.fr/calendar/ical/1234…"
    with db_vide.connect() as c:
        stocke = c.execute(text("SELECT ical_url_chiffre FROM property")).scalar()
        journal = c.execute(text("SELECT string_agg(coalesce(before::text, '') || coalesce(after::text, ''), '') "
                                 "FROM audit_log")).scalar()
        messages = c.execute(text("SELECT string_agg(coalesce(message, ''), '') FROM calendar_sync")).scalar()
    for contenu in (reponse.text, str(etat), stocke, journal, messages):
        assert "JETON-SECRET" not in contenu


def test_synchronisation_idempotente_et_retraits(connecte, db_vide, flux):
    # Le blocage doit rester à venir quelle que soit la date d'exécution : on le recule d'un an
    avenir = ICS.replace("20261120", "20271120").replace("20261125", "20271125")
    flux["ics"] = avenir
    assert connecte.put("/api/calendrier/lien", json={"url": LIEN}).json()["synchronisation"] == "en_cours"
    premiere = _derniere(connecte)
    assert premiere["status"] == "ok" and "3 nouveau(x)" in premiere["message"]
    assert premiere["origine"] == "enregistrement"
    assert "0 nouveau(x), 0 modifié(s), 0 retiré(s)" in _synchroniser(connecte)["message"]
    # La réservation est décalée d'un jour, le 2e blocage disparaît (dates futures : retiré, pas effacé)
    flux["ics"] = avenir.replace("DTEND;VALUE=DATE:20261108", "DTEND;VALUE=DATE:20261109").replace(
        "UID:1418fb94e984-0003@airbnb.com", "UID:remplace@airbnb.com").replace("20271120", "20271220").replace(
        "20271125", "20271222")
    assert "1 nouveau(x), 1 modifié(s), 1 retiré(s)" in _synchroniser(connecte)["message"]
    with db_vide.connect() as c:
        assert c.execute(text("SELECT count(*), count(removed_at) FROM airbnb_calendar_event")).one() == (4, 1)


def test_echec_de_synchronisation_sans_perte(connecte, db_vide, flux):
    connecte.put("/api/calendrier/lien", json={"url": LIEN})
    flux["erreur"] = TimeoutError("délai dépassé")
    resultat = _synchroniser(connecte)
    assert resultat["status"] == "erreur" and "conservées" in resultat["message"]
    flux["erreur"], flux["ics"] = None, "<html>page de connexion</html>"
    assert _synchroniser(connecte)["status"] == "erreur"
    with db_vide.connect() as c:
        assert c.execute(text("SELECT count(*) FROM airbnb_calendar_event WHERE removed_at IS NULL")).scalar() == 3


def test_blocages_et_vue_mensuelle(connecte, flux):
    connecte.put("/api/calendrier/lien", json={"url": LIEN})
    connecte.post("/api/reservations", json={"source": "agence", "check_in": "2026-11-10", "check_out": "2026-11-15",
                                             "guest_label": "B"})
    blocage = {"start_date": "2026-11-20", "end_date": "2026-11-25", "reason": "usage_proprietaire"}
    assert connecte.post("/api/blocages", json=blocage).status_code == 201
    assert connecte.post("/api/blocages", json={**blocage, "start_date": "2026-11-24", "end_date": "2026-11-27"}
                         ).status_code == 409
    vue = connecte.get("/api/calendrier/mois", params={"mois": "2026-11"}).json()
    jours = {j["date"][-2:]: j for j in vue["jours"]}
    assert jours["03"]["airbnb"] == {"kind": "reserve", "code": "HMABCD1234"}
    assert jours["03"]["ecarts"] == ["airbnb_non_declare"]  # réservé sur Airbnb, non déclaré
    assert jours["10"]["sejour"]["source"] == "agence" and jours["10"]["ecarts"] == []
    assert jours["21"]["blocage"]["reason"] == "usage_proprietaire" and jours["21"]["ecarts"] == []
    assert [e["type"] for e in vue["ecarts_du_mois"]] == ["airbnb_non_declare"]


def test_synchronisation_sans_lien_refusee_et_appel_reseau_hors_transaction(connecte, db_vide, monkeypatch):
    assert connecte.post("/api/calendrier/synchroniser").status_code == 409

    # Pendant le téléchargement, aucune connexion de l'application n'a de transaction ouverte
    ouvertes = []

    def lent(url):
        with db_vide.connect() as c:
            ouvertes.extend(c.execute(text(
                "SELECT application_name, state, left(query, 120) FROM pg_stat_activity "
                "WHERE datname = current_database() AND state LIKE 'idle in transaction%'")).all())
        return ICS

    monkeypatch.setattr(calendrier, "telecharger", lent)
    connecte.put("/api/calendrier/lien", json={"url": LIEN})
    assert _derniere(connecte)["status"] == "ok"
    assert _synchroniser(connecte)["status"] == "ok"
    assert ouvertes == []

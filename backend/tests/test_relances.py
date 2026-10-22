"""Relance automatique du compte rendu : délai contractuel, activation, rythme, arrêt, erreurs."""

from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services import relances
from tests.conftest import besoin_db
from tests.test_api_metier import _importer

pytestmark = besoin_db
CONCIERGERIE = "Fortuné TOUPE <conciergerie@example.org>"
MOT_DE_PASSE_SMTP = "mot-de-passe-application-secret"


@pytest.fixture
def reglages(monkeypatch, db_vide):
    from app.core import config
    for cle, valeur in {"SMTP_USER": "proprietaire@example.org", "SMTP_PASSWORD": MOT_DE_PASSE_SMTP,
                        "RELANCE_ACTIVE": "true", "RELANCE_DESTINATAIRE": CONCIERGERIE,
                        "RELANCE_COPIE": "proprietaire@example.org"}.items():
        monkeypatch.setenv(cle, valeur)
    config.get_settings.cache_clear()
    _importer(db_vide)  # dernier compte rendu : n°10, jusqu'au 19/08/2026 → échéance 03/10/2026
    envoyes = []
    yield envoyes
    config.get_settings.cache_clear()


def _executer(db_vide, jour, envoyes, **options):
    with Session(db_vide) as db:
        resultat = relances.executer(db, aujourd_hui=jour, envoyeur=envoyes.append, **options)
        db.commit()
    return resultat


def test_pas_de_relance_dans_le_delai_contractuel(db_vide, reglages):
    assert _executer(db_vide, date(2026, 10, 3), reglages) == "Aucune relance à envoyer aujourd'hui."
    assert reglages == []


def test_essai_n_envoie_rien(db_vide, reglages):
    apercu = _executer(db_vide, date(2026, 10, 22), reglages, essai=True)
    assert apercu.startswith("[ESSAI")
    assert "période débutant le 19/08/2026" in apercu and "arrivé à échéance le 03/10/2026" in apercu
    assert "n°10" in apercu and "article 3" in apercu
    assert reglages == []
    with db_vide.connect() as c:
        assert c.execute(text("SELECT count(*) FROM email_reminder")).scalar() == 0


def test_envoi_puis_rythme_hebdomadaire_puis_arret(connecte, db_vide, reglages):
    assert _executer(db_vide, date(2026, 10, 22), reglages) == f"Relance envoye à {CONCIERGERIE}"
    message = reglages[0]
    assert (message["To"], message["Cc"]) == (CONCIERGERIE, "proprietaire@example.org")
    assert message["From"] == "Alex Cahon <proprietaire@example.org>"
    assert message["Subject"].startswith("Compte rendu de gestion")
    assert _executer(db_vide, date(2026, 10, 28), reglages) == "Aucune relance à envoyer aujourd'hui."  # < 7 jours
    _executer(db_vide, date(2026, 10, 29), reglages)
    assert reglages[1]["Subject"].startswith("Relance : ") and "relance n°2" in reglages[1].get_content()
    # Le compte rendu n°11 (jusqu'au 19/09) est saisi : plus de relance pour lui ; le n°12 est dû au 03/11
    connecte.post("/api/comptes-rendus", json={"number": 11, "period_start": "2026-08-19", "period_end": "2026-09-19"})
    assert _executer(db_vide, date(2026, 11, 3), reglages) == "Aucune relance à envoyer aujourd'hui."
    _executer(db_vide, date(2026, 11, 4), reglages)
    assert not reglages[2]["Subject"].startswith("Relance : ")  # nouvelle période : première relance
    assert "période à partir du 19/09/2026" in reglages[2]["Subject"]
    with db_vide.connect() as c:
        assert c.execute(text("SELECT count(*) FROM audit_log WHERE action = 'relance_compte_rendu'")).scalar() == 3


def test_desactivee_par_defaut(db_vide, reglages, monkeypatch):
    from app.core import config
    monkeypatch.setenv("RELANCE_ACTIVE", "false")
    config.get_settings.cache_clear()
    assert "pas activées" in _executer(db_vide, date(2026, 10, 22), reglages)
    assert reglages == []


def test_erreur_d_envoi_journalisee_sans_le_mot_de_passe(db_vide, reglages):
    def en_panne(message):
        raise ConnectionRefusedError("serveur SMTP injoignable")

    with Session(db_vide) as db:
        resultat = relances.executer(db, aujourd_hui=date(2026, 10, 22), envoyeur=en_panne)
        db.commit()
    assert resultat.startswith("Relance erreur")
    with db_vide.connect() as c:
        statut, detail = c.execute(text("SELECT status, message FROM email_reminder")).one()
        journal = c.execute(text("SELECT string_agg(after::text, '') FROM audit_log")).scalar()
    assert statut == "erreur" and "injoignable" in detail
    assert MOT_DE_PASSE_SMTP not in detail + journal

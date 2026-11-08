"""Migrations sur une vraie base PostgreSQL (exécutés en CI, base jetable désignée par TEST_DATABASE_URL)."""

import os

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [pytest.mark.db, pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL absente (exécuté en CI)")]


@pytest.fixture
def alembic_cfg(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", URL)
    from app.core import config, db
    config.get_settings.cache_clear()
    db.get_engine.cache_clear()
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "alembic"))
    command.downgrade(cfg, "base")
    yield cfg
    config.get_settings.cache_clear()
    db.get_engine.cache_clear()


def test_montee_descente_montee(alembic_cfg):
    command.upgrade(alembic_cfg, "head")
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")
    with create_engine(URL).connect() as c:
        assert c.execute(text("SELECT code, minor_units FROM currency ORDER BY code")).all() == [
            ("EUR", 2), ("USD", 2), ("XOF", 0)]


def test_journal_en_ajout_seul(alembic_cfg):
    command.upgrade(alembic_cfg, "head")
    engine = create_engine(URL)
    with engine.begin() as c:
        c.execute(text("INSERT INTO audit_log (action) VALUES ('test')"))
    for requete in ("UPDATE audit_log SET action = 'falsifié'", "DELETE FROM audit_log", "TRUNCATE audit_log"):
        with pytest.raises(DBAPIError, match="ajout seul"), engine.begin() as c:
            c.execute(text(requete))


def test_health_avec_base(alembic_cfg):
    command.upgrade(alembic_cfg, "head")
    from app.main import app
    reponse = TestClient(app).get("/api/health")
    assert reponse.status_code == 200
    derniere = ScriptDirectory.from_config(alembic_cfg).get_current_head()
    assert reponse.json() == {"status": "ok", "version": "0.1.0", "database": "ok", "migration": derniere}


def test_descente_et_remontee_de_0013_avec_un_lecteur(alembic_cfg):
    """0013 (lecteurs sans double authentification) se descend et se remonte, même avec un lecteur en base."""
    command.upgrade(alembic_cfg, "head")
    engine = create_engine(URL)
    contrainte = ("SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                  "WHERE conname = 'ck_app_user_lecteur_encadre'")
    lecteur = ("INSERT INTO app_user (username, password_hash, role, expires_at) "
               "VALUES (:u, 'h', 'lecteur', now() + interval '30 days')")
    with engine.begin() as c:
        c.execute(text(lecteur), {"u": "cabinet"})

    command.downgrade(alembic_cfg, "0012")
    with engine.connect() as c:
        definition = c.execute(text(contrainte)).scalar()
        assert "totp_secret_chiffre IS NOT NULL" in definition  # contrainte de 0012 rétablie
        assert c.execute(text("SELECT count(*) FROM app_user WHERE username = 'cabinet'")).scalar() == 1
    with pytest.raises(DBAPIError), engine.begin() as c:  # appliquée aux nouveaux comptes
        c.execute(text(lecteur), {"u": "autre"})

    command.upgrade(alembic_cfg, "head")
    with engine.connect() as c:
        assert "totp" not in c.execute(text(contrainte)).scalar()
    with engine.begin() as c:
        c.execute(text(lecteur), {"u": "autre"})


def test_modeles_conformes_aux_migrations(alembic_cfg):
    """Équivalent d'« alembic check » : aucune différence entre les modèles SQLAlchemy et le schéma migré."""
    command.upgrade(alembic_cfg, "head")
    command.check(alembic_cfg)

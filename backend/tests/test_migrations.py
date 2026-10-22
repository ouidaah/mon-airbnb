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

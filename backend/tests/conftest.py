"""Fixtures des tests sur base PostgreSQL (TEST_DATABASE_URL). Sans cette variable, ces tests sont ignorés."""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

URL = os.environ.get("TEST_DATABASE_URL")
BACKEND = Path(__file__).parent.parent
MOT_DE_PASSE = "Un-mot-de-passe-de-test-solide-2026"
TABLES_MUTABLES = (
    "presence_day", "presence_capture", "task_run", "internet_recharge",
    "anomaly", "import_row", "import_batch", "email_reminder", "airbnb_calendar_event", "calendar_sync",
    "calendar_block", "concierge_statement_line", "expense_document", "expense", "money_movement", "payout",
    "reservation", "concierge_statement", "document", "user_session", "login_attempt", "audit_log", "app_user",
)

besoin_db = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL absente (exécuté en CI)")


def alembic_config() -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    return cfg


def _reinitialiser_caches():
    from app.core import config, db
    config.get_settings.cache_clear()
    db.get_engine.cache_clear()


@pytest.fixture(scope="session")
def base_migree():
    os.environ["DATABASE_URL"] = URL
    _reinitialiser_caches()
    command.downgrade(alembic_config(), "base")
    command.upgrade(alembic_config(), "head")
    return create_engine(URL)


@pytest.fixture
def db_vide(base_migree, tmp_path, monkeypatch):
    """Base migrée, données de test effacées (le trigger du journal est suspendu le temps du nettoyage)."""
    monkeypatch.setenv("DATABASE_URL", URL)
    monkeypatch.setenv("DOCUMENTS_DIR", str(tmp_path / "documents"))
    _reinitialiser_caches()
    with base_migree.begin() as c:
        c.execute(text("ALTER TABLE audit_log DISABLE TRIGGER audit_log_append_only"))
        c.execute(text(f"TRUNCATE {', '.join(TABLES_MUTABLES)} RESTART IDENTITY CASCADE"))
        c.execute(text("ALTER TABLE audit_log ENABLE TRIGGER audit_log_append_only"))
        c.execute(text("DELETE FROM expense_category WHERE system_key IS NULL"))
        c.execute(text("DELETE FROM supplier WHERE kind <> 'conciergerie'"))
        c.execute(text("UPDATE property SET ical_url_chiffre = NULL"))
        # Le contrat de référence (migration 0008) est vidé en cascade avec les documents : on le recrée
        c.execute(text("DELETE FROM contract_terms; DELETE FROM management_contract"))
        c.execute(text("INSERT INTO management_contract (property_id, supplier_id, title, signed_on) "
                       "SELECT p.id, s.id, 'Contrat de test', DATE '2025-09-05' FROM property p, supplier s "
                       "WHERE s.kind = 'conciergerie' ORDER BY p.id, s.id LIMIT 1"))
        c.execute(text("INSERT INTO contract_terms (contract_id, effective_from, commission_rate, commission_base, "
                       "investment_value, report_delay_days, tolerance_amount, change_reason) SELECT id, "
                       "DATE '2025-09-05', 0.20, 'benefice_periode', 10607130, 45, 1, 'test' FROM management_contract"))
    yield base_migree
    _reinitialiser_caches()


@pytest.fixture
def admin(db_vide):
    from app.core.security import hacher
    with db_vide.begin() as c:
        c.execute(text("INSERT INTO app_user (username, password_hash) VALUES ('proprietaire', :h)"),
                  {"h": hacher(MOT_DE_PASSE)})
    return "proprietaire"


@pytest.fixture
def client(db_vide):
    from fastapi.testclient import TestClient

    from app.main import app
    return TestClient(app)


@pytest.fixture
def connecte(client, admin):
    """Client connecté ; le jeton CSRF est ajouté à toutes ses requêtes."""
    reponse = client.post("/api/auth/login", json={"username": admin, "password": MOT_DE_PASSE})
    assert reponse.status_code == 200, reponse.text
    client.headers["X-CSRF-Token"] = reponse.json()["csrf_token"]
    return client

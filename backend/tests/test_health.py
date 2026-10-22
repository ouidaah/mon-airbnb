from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.core.db import get_session
from app.main import app


class SessionEnPanne:
    def execute(self, *args, **kwargs):
        raise OperationalError("SELECT 1", {}, Exception("connexion refusée"))


def test_health_signale_une_base_indisponible_sans_planter():
    app.dependency_overrides[get_session] = lambda: SessionEnPanne()
    try:
        reponse = TestClient(app).get("/api/health")
    finally:
        app.dependency_overrides.clear()
    assert reponse.status_code == 503
    assert reponse.json()["database"] == "indisponible"
    assert "connexion refusée" not in reponse.text  # aucun détail technique exposé

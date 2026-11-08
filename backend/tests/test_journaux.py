"""Journaux JSON, référence de requête et erreurs imprévues (revue du 08/11/2026)."""

import json
import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core import journaux


def _application() -> FastAPI:
    app = FastAPI()
    journaux.installer(app)

    @app.get("/ok")
    def ok():
        journaux.logger.info("traitement")
        return {"ok": True}

    @app.get("/panne")
    def panne():
        raise RuntimeError("détail technique à ne pas montrer")

    return app


def test_erreur_imprevue_journalisee_avec_sa_reference(capsys):
    journaux.configurer()
    client = TestClient(_application(), raise_server_exceptions=False)
    reponse = client.get("/panne?mot_de_passe=secret")
    assert reponse.status_code == 500
    reference = reponse.headers["X-Request-ID"]
    assert reponse.json() == {"detail": f"Erreur interne. Référence à communiquer : {reference}."}
    ligne = json.loads(capsys.readouterr().err.strip().splitlines()[-1])
    assert (ligne["niveau"], ligne["requete"], ligne["chemin"], ligne["statut"]) == ("ERROR", reference, "/panne", 500)
    assert "RuntimeError: détail technique" in ligne["trace"] and "date" in ligne
    assert "secret" not in json.dumps(ligne)  # ni paramètres ni corps de requête dans les journaux


def test_reference_reprise_ou_creee_et_presente_dans_les_journaux(capsys):
    journaux.configurer()
    client = TestClient(_application())
    assert client.get("/ok", headers={"X-Request-ID": "nginx-abc12345"}).headers["X-Request-ID"] == "nginx-abc12345"
    ligne = json.loads(capsys.readouterr().err.strip().splitlines()[-1])
    assert (ligne["message"], ligne["requete"]) == ("traitement", "nginx-abc12345")
    # Une référence invalide (injection dans les journaux) est remplacée
    remplacee = client.get("/ok", headers={"X-Request-ID": "abcdefgh-ok\t"}).headers["X-Request-ID"]
    assert len(remplacee) == 12 and remplacee.isalnum()


def test_application_principale_equipee():
    from app.main import app
    assert Exception in app.exception_handlers
    assert logging.getLogger("monairbnb").handlers[0].formatter.__class__ is journaux.FormatJson

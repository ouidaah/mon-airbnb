"""Point d'entrée de l'API Mon Airbnb."""

import logging

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import __version__
from app.api import (
    auth,
    calendrier,
    comptes,
    conciergerie,
    controle,
    depenses,
    exports,
    imports,
    presence,
    referentiels,
    reservations,
    suivi,
    tableau,
)
from app.core import journaux
from app.core.config import get_settings
from app.core.db import get_session

journaux.configurer()
logger = logging.getLogger("monairbnb")

settings = get_settings()
app = FastAPI(
    title="Mon Airbnb",
    version=__version__,
    # Documentation interactive désactivée en production : application privée
    docs_url=None if settings.is_production else "/api/docs",
    redoc_url=None,
    openapi_url=None if settings.is_production else "/api/openapi.json",
)

journaux.installer(app)

# Seules routes publiques : santé et connexion. Toutes les autres exigent une session (dépendance `contexte`).
ROUTES_PUBLIQUES = {"/api/health", "/api/auth/login", "/api/docs", "/api/openapi.json", "/api/docs/oauth2-redirect"}

app.include_router(auth.public)
for module in (auth, referentiels, conciergerie, depenses, reservations, tableau, calendrier, imports, controle,
               suivi, exports, presence, comptes):
    app.include_router(module.protege if module is auth else module.router)


@app.get("/api/health")
def health(session: Session = Depends(get_session)) -> JSONResponse:
    """État de l'application et de la base. Ne révèle aucune donnée métier."""
    try:
        revision = session.execute(text("SELECT version_num FROM alembic_version")).scalar()
        database = "ok"
    except SQLAlchemyError:
        logger.exception("Base de données indisponible")
        revision, database = None, "indisponible"
    body = {"status": "ok" if database == "ok" else "degrade", "version": __version__,
            "database": database, "migration": revision}
    return JSONResponse(body, status_code=200 if database == "ok" else 503)

"""Journaux de l'application : une ligne JSON horodatée par événement, avec la référence de la requête.

Chaque requête reçoit une référence (en-tête X-Request-ID, reprise si Nginx en fournit une). Une erreur imprévue
est journalisée avec sa trace et cette référence ; l'utilisateur reçoit un message neutre qui la cite, ce qui
permet de retrouver l'incident avec `docker compose logs api | grep <référence>`.

Jamais de corps de requête ni de paramètres dans les journaux : ils peuvent contenir des mots de passe.
"""

import json
import logging
import logging.config
import re
import secrets
from contextvars import ContextVar
from datetime import UTC, datetime

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

reference_requete: ContextVar[str | None] = ContextVar("reference_requete", default=None)
REFERENCE_VALIDE = re.compile(r"[A-Za-z0-9-]{8,64}")
logger = logging.getLogger("monairbnb")


class FormatJson(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        ligne = {"date": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
                 "niveau": record.levelname, "source": record.name, "message": record.getMessage()}
        if reference := reference_requete.get():
            ligne["requete"] = reference
        for champ in ("methode", "chemin", "statut"):
            if hasattr(record, champ):
                ligne[champ] = getattr(record, champ)
        if record.exc_info:
            ligne["trace"] = self.formatException(record.exc_info)
        return json.dumps(ligne, ensure_ascii=False)


def configurer() -> None:
    logging.config.dictConfig({
        "version": 1,
        "disable_existing_loggers": False,  # garde les journaux d'uvicorn (accès, démarrage)
        "formatters": {"json": {"()": FormatJson}},
        "handlers": {"sortie": {"class": "logging.StreamHandler", "formatter": "json"}},
        "loggers": {"monairbnb": {"handlers": ["sortie"], "level": "INFO", "propagate": False}},
    })


def installer(app: FastAPI) -> None:
    @app.middleware("http")
    async def referencer(request: Request, call_next):
        recue = request.headers.get("x-request-id", "")
        reference = recue if REFERENCE_VALIDE.fullmatch(recue) else secrets.token_hex(6)
        request.state.reference = reference  # relue par le gestionnaire d'erreurs, qui s'exécute hors de ce middleware
        jeton = reference_requete.set(reference)
        try:
            reponse = await call_next(request)
        finally:
            reference_requete.reset(jeton)
        reponse.headers["X-Request-ID"] = reference
        return reponse

    @app.exception_handler(Exception)
    async def erreur_imprevue(request: Request, erreur: Exception) -> JSONResponse:
        # Appelé par la couche ServerErrorMiddleware, hors du middleware ci-dessus : référence relue dans l'état
        reference = getattr(request.state, "reference", None) or secrets.token_hex(6)
        jeton = reference_requete.set(reference)
        try:
            logger.error("Erreur imprévue", exc_info=erreur,
                         extra={"methode": request.method, "chemin": request.url.path, "statut": 500})
        finally:
            reference_requete.reset(jeton)
        return JSONResponse({"detail": f"Erreur interne. Référence à communiquer : {reference}."}, status_code=500,
                            headers={"X-Request-ID": reference})

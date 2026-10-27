"""Téléchargement des exports CSV et Excel (Sprint 6)."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from app.api.deps import Contexte, contexte
from app.services import exports
from app.services.audit import journaliser

router = APIRouter(prefix="/api", tags=["exports"])
TYPES = {"csv": "text/csv; charset=utf-8",
         "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


@router.get("/exports/{jeu}/{format_fichier}")
def exporter(jeu: str, format_fichier: Literal["csv", "xlsx"], euros: bool = True, ctx: Contexte = Depends(contexte)):
    if jeu not in exports.JEUX:
        raise HTTPException(404, "Export inconnu.")
    donnees = exports.points(ctx.db, ctx.categories_masquees) if jeu == "points" else exports.JEUX[jeu](ctx.db)
    if euros:
        donnees = exports.avec_euros(donnees)
    contenu = exports.en_csv(donnees) if format_fichier == "csv" else exports.en_xlsx(donnees)
    journaliser(ctx.db, "export", **ctx.journal(), apres={"jeu": jeu, "format": format_fichier,
                                                          "lignes": len(donnees.lignes)})
    ctx.db.commit()
    nom = f"mon-airbnb-{jeu}-{date.today():%Y-%m-%d}.{format_fichier}"
    return Response(contenu, media_type=TYPES[format_fichier],
                    headers={"Content-Disposition": f'attachment; filename="{nom}"', "Cache-Control": "no-store"})

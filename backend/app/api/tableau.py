"""Tableau de bord : indicateurs d'une période et série mensuelle."""

import re

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import Contexte, contexte
from app.services.tableau import tableau_de_bord

router = APIRouter(prefix="/api", tags=["tableau de bord"])
FORMAT_MOIS = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


@router.get("/tableau-de-bord")
def lire(debut: str | None = None, fin: str | None = None, ctx: Contexte = Depends(contexte)):
    """`debut` et `fin` au format AAAA-MM (par défaut : de la mise en location au mois en cours)."""
    for valeur in (debut, fin):
        if valeur and not FORMAT_MOIS.match(valeur):
            raise HTTPException(422, "Mois attendu au format AAAA-MM.")
    return tableau_de_bord(ctx.db, debut, fin)

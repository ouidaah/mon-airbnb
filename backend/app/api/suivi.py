"""Internet (rechargements Isocel) et page Santé (Sprint 6)."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app.api.deps import Contexte, contexte
from app.models import TaskRun
from app.services import internet, taches
from app.services.audit import journaliser

router = APIRouter(prefix="/api", tags=["suivi"])


@router.get("/internet")
def internet_suivi(ctx: Contexte = Depends(contexte)):
    resultat = internet.rapprochement(ctx.db)
    dernier = ctx.db.scalar(select(TaskRun).where(TaskRun.task == "internet").order_by(TaskRun.started_at.desc()))
    resultat["dernier_releve"] = None if dernier is None else {
        "date": dernier.started_at.isoformat(), "statut": dernier.status, "message": dernier.message}
    return resultat


@router.post("/internet/releve")
def relever_maintenant(ctx: Contexte = Depends(contexte)):
    debut = datetime.now(UTC)
    try:
        bilan = internet.relever(ctx.db)
    except internet.ReleveImpossible as erreur:
        ctx.db.rollback()
        taches.enregistrer(ctx.db, "internet", "erreur", f"relevé manuel impossible : {erreur}", debut=debut)
        ctx.db.commit()
        raise HTTPException(502, f"Relevé impossible : {erreur}. Les rechargements déjà relevés sont conservés.") \
            from None
    message = f"{bilan['nouveaux']} nouveau(x) rechargement(s), {bilan['total']} au total"
    taches.enregistrer(ctx.db, "internet", "ok", f"relevé manuel : {message}", details=bilan, debut=debut)
    journaliser(ctx.db, "releve_internet", **ctx.journal(), apres=bilan)
    ctx.db.commit()
    return bilan


@router.get("/sante")
def sante(ctx: Contexte = Depends(contexte)):
    return taches.sante(ctx.db)

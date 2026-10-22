"""Imports de fichiers Airbnb (prévisualisation, confirmation, annulation) et rapprochement (Sprint 4)."""

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select

from app.api.deps import Contexte, contexte
from app.models import ImportBatch
from app.services import imports
from app.services.rapprochement import rapprochement

router = APIRouter(prefix="/api", tags=["imports"])


def _sortie(lot: ImportBatch, avec_lignes: bool = True) -> dict:
    sortie = {"id": lot.id, "fichier": lot.original_filename, "adaptateur": lot.adapter_key,
              "version": lot.adapter_version, "statut": lot.status, "compte": lot.counts,
              "couverture": [lot.coverage_start.isoformat(), lot.coverage_end.isoformat()]
              if lot.coverage_start else None,
              "cree_le": lot.created_at.isoformat(),
              "confirme_le": lot.confirmed_at.isoformat() if lot.confirmed_at else None}
    if avec_lignes:
        sortie["lignes"] = [{"ligne": r.row_number, "statut": r.status, "messages": r.messages,
                             "donnees": {k: v for k, v in (r.normalized or {}).items() if k != "avant"},
                             "reservation_id": r.reservation_id} for r in lot.rows]
    return sortie


def _lot(ctx: Contexte, import_id: int) -> ImportBatch:
    lot = ctx.db.get(ImportBatch, import_id)
    if lot is None:
        raise HTTPException(404, "Import introuvable.")
    return lot


@router.get("/imports")
def lister(ctx: Contexte = Depends(contexte)):
    return [_sortie(lot, avec_lignes=False)
            for lot in ctx.db.scalars(select(ImportBatch).order_by(ImportBatch.created_at.desc()))]


@router.post("/imports", status_code=201)
async def deposer(fichier: UploadFile = File(...), ctx: Contexte = Depends(contexte)):
    contenu = await fichier.read(imports.TAILLE_MAX + 1)
    lot = imports.previsualiser(ctx.db, contenu, fichier.filename or "export.csv", **ctx.journal())
    ctx.db.commit()
    return _sortie(lot)


@router.get("/imports/{import_id}")
def lire(import_id: int, ctx: Contexte = Depends(contexte)):
    return _sortie(_lot(ctx, import_id))


@router.post("/imports/{import_id}/confirmer")
def confirmer(import_id: int, ctx: Contexte = Depends(contexte)):
    lot = imports.confirmer(ctx.db, _lot(ctx, import_id), **ctx.journal())
    ctx.db.commit()
    return _sortie(lot)


@router.post("/imports/{import_id}/annuler")
def annuler(import_id: int, ctx: Contexte = Depends(contexte)):
    lot = imports.annuler(ctx.db, _lot(ctx, import_id), **ctx.journal())
    ctx.db.commit()
    return _sortie(lot)


@router.get("/rapprochement/airbnb")
def rapprochement_airbnb(ctx: Contexte = Depends(contexte)):
    return rapprochement(ctx.db)

"""Présence (Sprint 7) : captures du calendrier de la caméra, jours observés, synthèse."""

import re
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.api.deps import Contexte, contexte
from app.core.config import get_settings
from app.models import PresenceCapture
from app.services import documents, presence
from app.services.audit import journaliser

router = APIRouter(prefix="/api", tags=["présence"])
FORMAT_MOIS = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


def _mois(texte: str) -> date:
    trouve = FORMAT_MOIS.match(texte)
    if not trouve:
        raise HTTPException(422, "Mois attendu au format AAAA-MM.")
    return date(int(trouve.group(1)), int(trouve.group(2)), 1)


class ValidationIn(BaseModel):
    couvert_du: date
    couvert_au: date
    jours_detectes: list[date] = Field(default_factory=list, max_length=31)


@router.get("/presence/mois")
def vue_mois(mois: str, ctx: Contexte = Depends(contexte)):
    return presence.mois(ctx.db, _mois(mois))


@router.get("/presence/synthese")
def synthese(ctx: Contexte = Depends(contexte)):
    return presence.synthese(ctx.db)


@router.post("/presence/captures", status_code=201)
async def deposer(fichier: UploadFile = File(...), mois: str = Form(...), pris_le: date = Form(...),
                  ctx: Contexte = Depends(contexte)):
    contenu = await fichier.read(get_settings().upload_max_bytes + 1)
    try:
        capture = presence.deposer(ctx.db, contenu, fichier.filename or "capture.png", _mois(mois), pris_le)
    except documents.JustificatifRefuse as refus:
        raise HTTPException(refus.statut, str(refus)) from None
    except presence.CaptureRefusee as refus:
        raise HTTPException(422, str(refus)) from None
    journaliser(ctx.db, "capture_presence_deposee", **ctx.journal(), entite=capture,
                apres={"mois": mois, "pris_le": pris_le.isoformat()})
    ctx.db.commit()
    return presence.capture_out(capture, [])


@router.post("/presence/captures/{capture_id}/valider")
def valider(capture_id: int, donnees: ValidationIn, ctx: Contexte = Depends(contexte)):
    capture = ctx.db.get(PresenceCapture, capture_id)
    if capture is None:
        raise HTTPException(404, "Capture introuvable.")
    try:
        presence.valider(ctx.db, capture, donnees.couvert_du, donnees.couvert_au, set(donnees.jours_detectes),
                         **ctx.journal())
    except presence.CaptureRefusee as refus:
        raise HTTPException(422, str(refus)) from None
    ctx.db.commit()
    return presence.capture_out(capture, presence.jours_detectes(ctx.db, capture))

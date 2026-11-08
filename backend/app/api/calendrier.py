"""Calendrier : vue mensuelle, écarts avec Airbnb, blocages, lien iCal et synchronisation (Sprint 3)."""

import re
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import Contexte, contexte
from app.models import CalendarBlock, CalendarSync
from app.services import calendrier
from app.services.audit import instantane, journaliser
from app.services.comptes_rendus import logement

router = APIRouter(prefix="/api", tags=["calendrier"])
FORMAT_MOIS = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


class BlocageIn(BaseModel):
    start_date: date
    end_date: date  # exclue (jour de reprise)
    reason: Literal["usage_proprietaire", "travaux", "non_commercialise", "autre"]
    note: Annotated[str, Field(max_length=500)] | None = None

    @model_validator(mode="after")
    def _dates(self):
        if self.end_date <= self.start_date:
            raise ValueError("la fin doit être après le début")
        return self


class LienIn(BaseModel):
    url: Annotated[str, Field(min_length=10, max_length=500)]


def _synchro(s: CalendarSync | None) -> dict | None:
    if s is None:
        return None
    return {"date": s.started_at.isoformat(), "status": s.status, "message": s.message, "origine": s.origin}


@router.get("/calendrier/mois")
def vue_mois(mois: str, ctx: Contexte = Depends(contexte)):
    trouve = FORMAT_MOIS.match(mois)
    if not trouve:
        raise HTTPException(422, "Mois attendu au format AAAA-MM.")
    return calendrier.mois(ctx.db, int(trouve.group(1)), int(trouve.group(2)), avec_presence=not ctx.lecteur)


@router.get("/calendrier/ecarts")
def ecarts(ctx: Contexte = Depends(contexte)):
    return calendrier.ecarts(ctx.db)


@router.get("/blocages")
def blocages(ctx: Contexte = Depends(contexte)):
    return [instantane(b) for b in ctx.db.scalars(select(CalendarBlock).order_by(CalendarBlock.start_date.desc()))]


@router.post("/blocages", status_code=201)
def creer_blocage(donnees: BlocageIn, ctx: Contexte = Depends(contexte)):
    blocage = CalendarBlock(**donnees.model_dump(), property_id=logement(ctx.db).id)
    ctx.db.add(blocage)
    try:
        ctx.db.flush()
    except IntegrityError:
        raise HTTPException(409, "Ces dates chevauchent un blocage existant.") from None
    journaliser(ctx.db, "blocage_cree", **ctx.journal(), entite=blocage, apres=instantane(blocage))
    ctx.db.commit()
    return instantane(blocage)


@router.delete("/blocages/{blocage_id}", status_code=204)
def supprimer_blocage(blocage_id: int, ctx: Contexte = Depends(contexte)):
    """Un blocage n'est pas une donnée financière : il peut être retiré (la suppression est journalisée)."""
    blocage = ctx.db.get(CalendarBlock, blocage_id)
    if blocage is None:
        raise HTTPException(404, "Blocage introuvable.")
    journaliser(ctx.db, "blocage_supprime", **ctx.journal(), entite=blocage, avant=instantane(blocage))
    ctx.db.delete(blocage)
    ctx.db.commit()


@router.get("/calendrier/synchronisation")
def etat_synchronisation(ctx: Contexte = Depends(contexte)):
    bien = logement(ctx.db)
    historique = list(ctx.db.scalars(select(CalendarSync).order_by(CalendarSync.started_at.desc()).limit(10)))
    lien = None
    if bien.ical_url_chiffre:
        try:
            lien = calendrier.masquer(calendrier.dechiffrer(bien.ical_url_chiffre))
        except calendrier.LienInvalide as erreur:
            lien = str(erreur)
    return {"configure": bien.ical_url_chiffre is not None, "lien_masque": lien,
            "derniere": _synchro(historique[0] if historique else None),
            "historique": [_synchro(s) for s in historique]}


@router.put("/calendrier/lien")
def enregistrer_lien(donnees: LienIn, taches: BackgroundTasks, ctx: Contexte = Depends(contexte)):
    try:
        url = calendrier.valider_lien(donnees.url)
    except calendrier.LienInvalide as erreur:
        raise HTTPException(422, str(erreur)) from None
    bien = logement(ctx.db)
    bien.ical_url_chiffre = calendrier.chiffrer(url)
    journaliser(ctx.db, "lien_calendrier_enregistre", **ctx.journal(), entite=bien,
                apres={"lien": calendrier.masquer(url)})  # jamais le lien complet dans le journal
    ctx.db.commit()
    # Première synchronisation après la réponse : résultat visible dans GET /calendrier/synchronisation
    taches.add_task(calendrier.synchroniser_en_arriere_plan, "enregistrement")
    return {"lien_masque": calendrier.masquer(url), "synchronisation": "en_cours"}


@router.delete("/calendrier/lien", status_code=204)
def retirer_lien(ctx: Contexte = Depends(contexte)):
    bien = logement(ctx.db)
    bien.ical_url_chiffre = None
    journaliser(ctx.db, "lien_calendrier_retire", **ctx.journal(), entite=bien)
    ctx.db.commit()


@router.post("/calendrier/synchroniser", status_code=202)
def lancer_synchronisation(taches: BackgroundTasks, ctx: Contexte = Depends(contexte)):
    if not logement(ctx.db).ical_url_chiffre:
        raise HTTPException(409, "Aucun lien de calendrier Airbnb enregistré.")
    # La session de la requête n'est fermée qu'après la tâche de fond : sa transaction de lecture est terminée ici,
    # sinon la connexion resterait « idle in transaction » pendant tout le téléchargement
    ctx.db.commit()
    taches.add_task(calendrier.synchroniser_en_arriere_plan, "manuel")
    return {"synchronisation": "en_cours"}

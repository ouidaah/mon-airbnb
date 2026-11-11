"""Anomalies, points à discuter, contrat de conciergerie, rapport mensuel (Sprint 5)."""

import re
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import Contexte, contexte
from app.models import Anomaly
from app.schemas import Montant, Taux
from app.services import anomalies, contrat, points, points_corriges, rapports
from app.services.audit import instantane, journaliser
from app.services.regularisation import regularisation

router = APIRouter(prefix="/api", tags=["contrôle"])
FORMAT_MOIS = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
ORDRE = {"important": 0, "a_verifier": 1, "info": 2}


def _anomalie(a: Anomaly) -> dict:
    return {"id": a.id, "regle": a.rule_key, "regle_libelle": anomalies.REGLES.get(a.rule_key, a.rule_key),
            "gravite": a.severity, "statut": a.status, "titre": a.title, "message": a.message, "details": a.details,
            "montant": str(a.amount) if a.amount is not None else None,
            "mois": a.period_month.isoformat() if a.period_month else None,
            "reservation_id": a.reservation_id, "expense_id": a.expense_id, "statement_id": a.statement_id,
            "detectee_le": a.detected_at.isoformat(), "note": a.resolution_note}


@router.get("/anomalies")
def lister(toutes: bool = False, ctx: Contexte = Depends(contexte)):
    requete = select(Anomaly)
    if not toutes:
        requete = requete.where(Anomaly.status.in_(("ouverte", "en_discussion")))
    if ctx.categories_masquees:
        requete = requete.where(Anomaly.rule_key.not_in(ctx.categories_masquees))
    liste = sorted(ctx.db.scalars(requete), key=lambda a: (ORDRE[a.severity], a.period_month or date.min, a.id))
    return [_anomalie(a) for a in liste]


@router.post("/anomalies/detecter")
def detecter(ctx: Contexte = Depends(contexte)):
    bilan = anomalies.detecter(ctx.db)
    ctx.db.commit()
    return bilan


class Traitement(BaseModel):
    statut: Literal["ouverte", "en_discussion", "justifiee", "confirmee", "close"]
    note: Annotated[str, Field(max_length=1000)] | None = None


@router.patch("/anomalies/{anomalie_id}")
def traiter(anomalie_id: int, donnees: Traitement, ctx: Contexte = Depends(contexte)):
    a = ctx.db.get(Anomaly, anomalie_id)
    if a is None:
        raise HTTPException(404, "Anomalie introuvable.")
    if donnees.statut in ("justifiee", "close") and not (donnees.note or "").strip():
        raise HTTPException(422, "Indiquez en quelques mots pourquoi ce point est justifié ou clos.")
    avant = {"statut": a.status, "note": a.resolution_note}
    a.status = donnees.statut
    if donnees.note is not None:
        a.resolution_note = donnees.note.strip() or None
    a.resolved_at = datetime.now(UTC) if donnees.statut in ("justifiee", "confirmee", "close") else None
    journaliser(ctx.db, "anomalie_traitee", **ctx.journal(), entite=a, avant=avant,
                apres={"statut": a.status, "note": a.resolution_note})
    ctx.db.commit()
    return _anomalie(a)


class Selection(BaseModel):
    ids: list[int] | None = None


@router.post("/anomalies/brouillon")
def brouillon(donnees: Selection, ctx: Contexte = Depends(contexte)):
    return points.brouillon(ctx.db, donnees.ids)


class Message(BaseModel):
    objet: Annotated[str, Field(min_length=3, max_length=300)]
    corps: Annotated[str, Field(min_length=10, max_length=20000)]
    ids: list[int] = []


@router.post("/conciergerie/message")
def envoyer_message(donnees: Message, ctx: Contexte = Depends(contexte)):
    resultat = points.envoyer(ctx.db, donnees.objet, donnees.corps, donnees.ids, **ctx.journal())
    ctx.db.commit()
    return {"message": resultat}


# --- Contrat ---

def _conditions(t) -> dict:
    return {k: (str(v) if isinstance(v, Decimal | date) else v) for k, v in instantane(t).items()
            if k not in ("contract_id", "created_at")}


@router.get("/contrat")
def lire_contrat(ctx: Contexte = Depends(contexte)):
    c = contrat.contrat(ctx.db)
    if c is None:
        return None
    return {"titre": c.title, "signe_le": c.signed_on.isoformat() if c.signed_on else None, "notes": c.notes,
            "versions": [_conditions(t) for t in contrat.historique(ctx.db)]}


class Conditions(BaseModel):
    effective_from: date
    commission_rate: Taux
    commission_base: Literal["benefice_periode", "brut", "net_airbnb"] = "benefice_periode"
    investment_value: Montant | None = None
    report_delay_days: Annotated[int, Field(ge=1, le=365)]
    approval_threshold: Montant | None = None
    cleaning_fee_per_stay: Montant | None = None
    tolerance_amount: Montant = Decimal(1)
    rent_deducted: bool = True
    rent_counted_from: date | None = None
    change_reason: Annotated[str, Field(min_length=3, max_length=1000)]


@router.post("/contrat/conditions", status_code=201)
def nouvelle_version(donnees: Conditions, ctx: Contexte = Depends(contexte)):
    version = contrat.nouvelle_version(ctx.db, donnees.model_dump(), **ctx.journal())
    ctx.db.commit()
    return _conditions(version)


@router.get("/conciergerie/regularisation")
def lire_regularisation(ctx: Contexte = Depends(contexte)):
    return regularisation(ctx.db)


def _pdf(contenu: bytes, nom: str) -> Response:
    return Response(contenu, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{nom}"', "Cache-Control": "no-store"})


@router.get("/comptes-rendus/{cr_id}/correction.pdf")
def pdf_correction(cr_id: int, ctx: Contexte = Depends(contexte)):
    """Déclaré / corrigé (loyer intégré, commission recalculée), à adresser à la conciergerie."""
    try:
        contenu, numero = points_corriges.pdf_point(ctx.db, cr_id)
    except points_corriges.PointIntrouvable as erreur:
        raise HTTPException(404, str(erreur)) from None
    journaliser(ctx.db, "correction_telechargee", **ctx.journal(), entity_type="concierge_statement", entity_id=cr_id)
    ctx.db.commit()
    return _pdf(contenu, f"compte-rendu-{numero}-correction.pdf")


@router.get("/conciergerie/corrections.pdf")
def pdf_corrections(ctx: Contexte = Depends(contexte)):
    try:
        contenu = points_corriges.pdf_tous(ctx.db)
    except points_corriges.PointIntrouvable as erreur:
        raise HTTPException(404, str(erreur)) from None
    journaliser(ctx.db, "corrections_telechargees", **ctx.journal(), entity_type="concierge_statement")
    ctx.db.commit()
    return _pdf(contenu, "comptes-rendus-corrections.pdf")


# --- Rapport mensuel ---

def _mois(valeur: str) -> tuple[int, int]:
    trouve = FORMAT_MOIS.match(valeur)
    if not trouve:
        raise HTTPException(422, "Mois attendu au format AAAA-MM.")
    return int(trouve.group(1)), int(trouve.group(2))


@router.get("/rapports/mensuel")
def rapport(mois: str, ctx: Contexte = Depends(contexte)):
    return rapports.rapport_mensuel(ctx.db, *_mois(mois), masquees=ctx.categories_masquees)


@router.get("/rapports/mensuel.pdf")
def rapport_pdf(mois: str, ctx: Contexte = Depends(contexte)):
    annee, numero = _mois(mois)
    contenu = rapports.pdf(rapports.rapport_mensuel(ctx.db, annee, numero, masquees=ctx.categories_masquees))
    journaliser(ctx.db, "rapport_telecharge", **ctx.journal(), entity_type="rapport", apres={"mois": mois})
    ctx.db.commit()
    return Response(contenu, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="mon-airbnb-rapport-{mois}.pdf"', "Cache-Control": "no-store"})

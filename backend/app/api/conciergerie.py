"""Comptes rendus de la conciergerie, solde dû et versements reçus."""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import Contexte, contexte
from app.models import Payout
from app.schemas import CompteRenduIn, CompteRenduOut, SoldeOut, VersementIn, VersementOut
from app.services import comptes_rendus
from app.services.audit import instantane, journaliser

router = APIRouter(prefix="/api", tags=["conciergerie"])


@router.get("/comptes-rendus", response_model=list[CompteRenduOut])
def lister(ctx: Contexte = Depends(contexte)):
    return comptes_rendus.tous(ctx.db)


@router.get("/comptes-rendus/{cr_id}", response_model=CompteRenduOut)
def lire(cr_id: int, ctx: Contexte = Depends(contexte)):
    for compte in comptes_rendus.tous(ctx.db, avec_lignes=True):
        if compte.id == cr_id:
            return compte
    raise HTTPException(404, "Compte rendu introuvable.")


@router.post("/comptes-rendus", response_model=CompteRenduOut, status_code=201)
def creer(donnees: CompteRenduIn, ctx: Contexte = Depends(contexte)):
    cr = comptes_rendus.creer(ctx.db, donnees, **ctx.journal())
    ctx.db.commit()
    return lire(cr.id, ctx)


@router.get("/conciergerie/solde", response_model=SoldeOut)
def solde(ctx: Contexte = Depends(contexte)):
    from app.services.regularisation import regularisation  # import local : dépendance circulaire

    resultat = comptes_rendus.solde(ctx.db)
    regul = regularisation(ctx.db)
    if regul["applicable"]:
        ecart = Decimal(regul["totaux"]["ecart"])
        resultat.regularisation_commission = ecart
        resultat.solde_du_regularise = resultat.solde_du_declare + ecart
    return resultat


@router.get("/versements", response_model=list[VersementOut])
def versements(ctx: Contexte = Depends(contexte)):
    return ctx.db.scalars(select(Payout).order_by(Payout.payout_date.desc(), Payout.id.desc())).all()


@router.post("/versements", response_model=VersementOut, status_code=201)
def creer_versement(donnees: VersementIn, ctx: Contexte = Depends(contexte)):
    versement = Payout(**donnees.model_dump(), property_id=comptes_rendus.logement(ctx.db).id)
    ctx.db.add(versement)
    try:
        ctx.db.flush()
    except IntegrityError:
        raise HTTPException(409, "Un versement avec cette référence existe déjà (doublon probable).") from None
    journaliser(ctx.db, "versement_cree", **ctx.journal(), entite=versement, apres=instantane(versement))
    ctx.db.commit()
    return versement

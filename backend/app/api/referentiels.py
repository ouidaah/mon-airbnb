"""Logement, catégories de dépenses, fournisseurs."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import Contexte, contexte
from app.models import ExpenseCategory, Supplier
from app.schemas import CategorieIn, CategorieOut, FournisseurIn, FournisseurOut, LogementOut
from app.services.audit import differences, instantane, journaliser
from app.services.comptes_rendus import logement, normaliser

router = APIRouter(prefix="/api", tags=["référentiels"])


@router.get("/logement", response_model=LogementOut)
def lire_logement(ctx: Contexte = Depends(contexte)):
    return logement(ctx.db)


@router.get("/categories", response_model=list[CategorieOut])
def categories(ctx: Contexte = Depends(contexte)):
    return ctx.db.scalars(select(ExpenseCategory).order_by(ExpenseCategory.sort_order, ExpenseCategory.name)).all()


def _verifier_parent(ctx: Contexte, parent_id: int | None, categorie_id: int | None = None):
    if parent_id is None:
        return
    parent = ctx.db.get(ExpenseCategory, parent_id)
    if parent is None or parent.parent_id is not None or parent.id == categorie_id:
        raise HTTPException(422, "Catégorie parente invalide (un seul niveau de sous-catégorie).")


@router.post("/categories", response_model=CategorieOut, status_code=201)
def creer_categorie(donnees: CategorieIn, ctx: Contexte = Depends(contexte)):
    _verifier_parent(ctx, donnees.parent_id)
    categorie = ExpenseCategory(**donnees.model_dump(), sort_order=100)
    ctx.db.add(categorie)
    try:
        ctx.db.flush()
    except IntegrityError:
        raise HTTPException(409, "Une catégorie porte déjà ce nom à ce niveau.") from None
    journaliser(ctx.db, "categorie_creee", **ctx.journal(), entite=categorie, apres=instantane(categorie))
    ctx.db.commit()
    return categorie


@router.patch("/categories/{categorie_id}", response_model=CategorieOut)
def modifier_categorie(categorie_id: int, donnees: CategorieIn, ctx: Contexte = Depends(contexte)):
    """Renommer, changer la nature ou désactiver. Une catégorie n'est jamais supprimée."""
    categorie = ctx.db.get(ExpenseCategory, categorie_id) or _introuvable()
    _verifier_parent(ctx, donnees.parent_id, categorie.id)
    avant = instantane(categorie)
    for cle, valeur in donnees.model_dump().items():
        setattr(categorie, cle, valeur)
    try:
        ctx.db.flush()
    except IntegrityError:
        raise HTTPException(409, "Une catégorie porte déjà ce nom à ce niveau.") from None
    journaliser(ctx.db, "categorie_modifiee", **ctx.journal(), entite=categorie,
                **dict(zip(("avant", "apres"), differences(avant, instantane(categorie)), strict=True)))
    ctx.db.commit()
    return categorie


@router.get("/fournisseurs", response_model=list[FournisseurOut])
def fournisseurs(ctx: Contexte = Depends(contexte)):
    return ctx.db.scalars(select(Supplier).order_by(Supplier.name)).all()


@router.post("/fournisseurs", response_model=FournisseurOut, status_code=201)
def creer_fournisseur(donnees: FournisseurIn, ctx: Contexte = Depends(contexte)):
    fournisseur = Supplier(**donnees.model_dump(), normalized_name=normaliser(donnees.name))
    ctx.db.add(fournisseur)
    try:
        ctx.db.flush()
    except IntegrityError:
        raise HTTPException(409, f"Un fournisseur « {donnees.name} » existe déjà (doublon probable).") from None
    journaliser(ctx.db, "fournisseur_cree", **ctx.journal(), entite=fournisseur, apres=instantane(fournisseur))
    ctx.db.commit()
    return fournisseur


@router.patch("/fournisseurs/{fournisseur_id}", response_model=FournisseurOut)
def modifier_fournisseur(fournisseur_id: int, donnees: FournisseurIn, ctx: Contexte = Depends(contexte)):
    fournisseur = ctx.db.get(Supplier, fournisseur_id) or _introuvable()
    avant = instantane(fournisseur)
    for cle, valeur in donnees.model_dump().items():
        setattr(fournisseur, cle, valeur)
    fournisseur.normalized_name = normaliser(donnees.name)
    try:
        ctx.db.flush()
    except IntegrityError:
        raise HTTPException(409, f"Un fournisseur « {donnees.name} » existe déjà.") from None
    journaliser(ctx.db, "fournisseur_modifie", **ctx.journal(), entite=fournisseur,
                **dict(zip(("avant", "apres"), differences(avant, instantane(fournisseur)), strict=True)))
    ctx.db.commit()
    return fournisseur


def _introuvable():
    raise HTTPException(404, "Élément introuvable.")

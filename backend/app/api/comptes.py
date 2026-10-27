"""Écran « Accès du cabinet » (Sprint 9) : comptes lecteurs gérés par le propriétaire depuis l'interface.

Créer ou prolonger un accès redemande le mot de passe du propriétaire (une session laissée ouverte ne suffit pas)
et chaque création lui est notifiée par e-mail. Le mot de passe du cabinet n'est affiché qu'une fois.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import Contexte, contexte
from app.core.security import verifier
from app.models import AppUser
from app.services import comptes
from app.services.audit import journaliser
from app.services.taches import notifier

router = APIRouter(prefix="/api", tags=["comptes"])


class Confirmation(BaseModel):
    mot_de_passe: str = Field(min_length=1, max_length=200)  # mot de passe du propriétaire


class NouveauLecteurIn(Confirmation):
    username: str = Field(min_length=3, max_length=64)
    organisation: str | None = Field(default=None, max_length=120)
    dernier_jour: date


class ProlongationIn(Confirmation):
    dernier_jour: date


def _proprietaire(ctx: Contexte) -> None:
    # Les lecteurs sont déjà arrêtés par `contexte` (écritures et chemin /api/comptes) : seconde barrière
    if ctx.user.role != "proprietaire":
        raise HTTPException(403, "Réservé au propriétaire.")


def _confirmer(ctx: Contexte, mot_de_passe: str) -> None:
    if not verifier(ctx.user.password_hash, mot_de_passe):
        journaliser(ctx.db, "confirmation_echec", **ctx.journal(), entite=ctx.user)
        ctx.db.commit()
        raise HTTPException(400, "Votre mot de passe est incorrect.")


def _compte(u: AppUser) -> dict:
    dernier = comptes.dernier_jour(u)
    return {"id": u.id, "username": u.username, "organisation": u.organisation, "actif": comptes.actif(u),
            "revoque": not u.is_active, "dernier_jour": dernier.isoformat() if dernier else None,
            "derniere_connexion": u.last_login_at.isoformat() if u.last_login_at else None,
            "cree_le": u.created_at.isoformat()}


def _lecteur(ctx: Contexte, user_id: int) -> AppUser:
    user = comptes.lecteur(ctx.db, user_id=user_id)
    if user is None:
        raise HTTPException(404, "Compte introuvable.")
    return user


@router.get("/comptes/lecteurs")
def lister(ctx: Contexte = Depends(contexte)):
    _proprietaire(ctx)
    return [_compte(u) for u in ctx.db.scalars(select(AppUser).where(AppUser.role == "lecteur")
                                               .order_by(AppUser.is_active.desc(), AppUser.created_at.desc()))]


@router.post("/comptes/lecteurs", status_code=201)
def creer(donnees: NouveauLecteurIn, ctx: Contexte = Depends(contexte)):
    _proprietaire(ctx)
    _confirmer(ctx, donnees.mot_de_passe)
    mot_de_passe = comptes.generer_mot_de_passe()
    try:
        user = comptes.creer_lecteur(ctx.db, donnees.username, mot_de_passe, donnees.dernier_jour,
                                     donnees.organisation, **ctx.journal())
    except comptes.CompteRefuse as refus:
        raise HTTPException(422, str(refus)) from None
    ctx.db.commit()
    notifier(f"Accès en lecture seule créé : {user.username}",
             f"Un accès en lecture seule a été créé depuis l'application pour « {user.username} »"
             f"{f' ({user.organisation})' if user.organisation else ''}, valable jusqu'au "
             f"{donnees.dernier_jour:%d/%m/%Y} inclus.\n\nSi vous n'êtes pas à l'origine de cette création, "
             "révoquez ce compte dans Plus → Accès du cabinet et changez votre mot de passe.")
    return {"compte": _compte(user), "mot_de_passe": mot_de_passe}


@router.post("/comptes/lecteurs/{user_id}/prolonger")
def prolonger(user_id: int, donnees: ProlongationIn, ctx: Contexte = Depends(contexte)):
    _proprietaire(ctx)
    _confirmer(ctx, donnees.mot_de_passe)
    user = _lecteur(ctx, user_id)
    if not user.is_active:
        raise HTTPException(409, "Ce compte est révoqué : réactivez-le.")
    try:
        comptes.prolonger(ctx.db, user, donnees.dernier_jour, **ctx.journal())
    except comptes.CompteRefuse as refus:
        raise HTTPException(422, str(refus)) from None
    ctx.db.commit()
    return _compte(user)


@router.post("/comptes/lecteurs/{user_id}/reactiver")
def reactiver(user_id: int, donnees: ProlongationIn, ctx: Contexte = Depends(contexte)):
    """Réactivation d'un compte révoqué ou expiré, ou nouveau mot de passe : affiché une seule fois."""
    _proprietaire(ctx)
    _confirmer(ctx, donnees.mot_de_passe)
    user = _lecteur(ctx, user_id)
    etait_actif = comptes.actif(user)
    mot_de_passe = comptes.generer_mot_de_passe()
    try:
        comptes.reactiver(ctx.db, user, mot_de_passe, donnees.dernier_jour, **ctx.journal())
    except comptes.CompteRefuse as refus:
        raise HTTPException(422, str(refus)) from None
    ctx.db.commit()
    action = "Nouveau mot de passe" if etait_actif else "Accès en lecture seule réactivé"
    notifier(f"{action} : {user.username}",
             f"{action} depuis l'application pour « {user.username} »"
             f"{f' ({user.organisation})' if user.organisation else ''}, valable jusqu'au "
             f"{donnees.dernier_jour:%d/%m/%Y} inclus.\n\nSi vous n'êtes pas à l'origine de cette action, "
             "révoquez ce compte dans Plus → Accès du cabinet et changez votre mot de passe.")
    return {"compte": _compte(user), "mot_de_passe": mot_de_passe}


@router.post("/comptes/lecteurs/{user_id}/revoquer")
def revoquer(user_id: int, ctx: Contexte = Depends(contexte)):
    # Pas de confirmation par mot de passe : couper un accès doit rester immédiat
    _proprietaire(ctx)
    user = _lecteur(ctx, user_id)
    if user.is_active:
        comptes.revoquer(ctx.db, user, **ctx.journal())
        ctx.db.commit()
    return _compte(user)

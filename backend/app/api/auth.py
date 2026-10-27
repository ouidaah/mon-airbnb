"""Connexion, déconnexion, session courante, changement de mot de passe."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import cast, func, select, update
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Session

from app.api.deps import Contexte, adresse_ip, contexte
from app.core import totp
from app.core.config import get_settings
from app.core.db import get_session
from app.core.security import empreinte, hacher, nouveau_jeton, probleme_mot_de_passe, verifier
from app.models import AppUser, LoginAttempt, UserSession
from app.services.audit import journaliser

public = APIRouter(prefix="/api/auth", tags=["authentification"])
protege = APIRouter(prefix="/api/auth", tags=["authentification"])

PALIERS_BLOCAGE_MINUTES = (1, 5, 15)  # au 5e échec, puis au 6e, puis à partir du 7e


class Identifiants(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=12)  # double authentification (comptes lecteurs)


class SessionOut(BaseModel):
    username: str
    csrf_token: str
    role: str = "proprietaire"
    organisation: str | None = None
    expire_le: datetime | None = None


def _session_out(user: AppUser, csrf: str) -> SessionOut:
    return SessionOut(username=user.username, csrf_token=csrf, role=user.role, organisation=user.organisation,
                      expire_le=user.expires_at)


class ChangementMotDePasse(BaseModel):
    actuel: str = Field(min_length=1, max_length=200)
    nouveau: str = Field(min_length=1, max_length=200)


def _blocage_restant(db: Session, username: str, ip: str | None, maintenant: datetime) -> int | None:
    """Minutes de blocage restantes, ou None. Calculé sur les tentatives (identifiant connu ou non)."""
    settings = get_settings()
    tentatives = db.execute(
        select(LoginAttempt.succeeded, LoginAttempt.at).where(LoginAttempt.username == username)
        .order_by(LoginAttempt.at.desc()).limit(50)
    ).all()
    echecs = 0
    for reussie, _ in tentatives:
        if reussie:
            break
        echecs += 1
    if echecs >= settings.login_max_failures:
        palier = PALIERS_BLOCAGE_MINUTES[min(echecs - settings.login_max_failures, len(PALIERS_BLOCAGE_MINUTES) - 1)]
        fin = tentatives[0].at + timedelta(minutes=palier)
        if maintenant < fin:
            return max(1, int((fin - maintenant).total_seconds() // 60) + 1)
    if ip:
        echecs_ip = db.scalar(select(func.count()).select_from(LoginAttempt).where(
            LoginAttempt.ip == cast(ip, INET), LoginAttempt.succeeded.is_(False),
            LoginAttempt.at > maintenant - timedelta(minutes=15)))
        if echecs_ip >= settings.login_ip_max_failures:
            return 15
    return None


def _poser_cookie(response: Response, jeton: str) -> None:
    settings = get_settings()
    response.set_cookie(settings.cookie_name, jeton, max_age=settings.session_max_days * 86400, path="/",
                        httponly=True, secure=settings.is_production, samesite="strict")


@public.post("/login", response_model=SessionOut)
def login(identifiants: Identifiants, request: Request, response: Response, db: Session = Depends(get_session)):
    settings = get_settings()
    maintenant = datetime.now(UTC)
    ip = adresse_ip(request)
    username = identifiants.username.strip().lower()

    minutes = _blocage_restant(db, username, ip, maintenant)
    if minutes is not None:
        # Journalisé, mais pas compté comme un nouvel échec : réessayer trop tôt ne prolonge pas le blocage
        journaliser(db, "connexion_bloquee", ip=ip, entity_type="app_user", apres={"username": username})
        db.commit()
        raise HTTPException(429, f"Trop de tentatives. Réessayez dans {minutes} minute(s).")

    user = db.scalar(select(AppUser).where(AppUser.username == username))
    if not verifier(user.password_hash if user else None, identifiants.password) or not user or not user.is_active:
        db.add(LoginAttempt(username=username, ip=ip, succeeded=False))
        journaliser(db, "connexion_echec", ip=ip, entity_type="app_user", apres={"username": username})
        db.commit()
        raise HTTPException(401, "Identifiant ou mot de passe incorrect.")
    if user.expires_at is not None and user.expires_at <= maintenant:
        journaliser(db, "connexion_compte_expire", user_id=user.id, ip=ip, entite=user)
        db.commit()
        raise HTTPException(401, "Cet accès a expiré. Contactez le propriétaire pour le prolonger.")
    if user.totp_secret_chiffre:
        if not identifiants.code:
            # Mot de passe correct : on demande le code sans compter d'échec (l'écran affiche le champ)
            raise HTTPException(401, {"code_requis": True, "message": "Saisissez le code à 6 chiffres de "
                                                                       "votre application d'authentification."})
        secret = totp.dechiffrer(user.totp_secret_chiffre)
        pas = totp.verifier(secret, identifiants.code, user.totp_last_step) if secret else None
        if pas is None:
            db.add(LoginAttempt(username=username, ip=ip, succeeded=False))
            journaliser(db, "connexion_echec_code", user_id=user.id, ip=ip, entite=user)
            db.commit()
            raise HTTPException(401, {"code_requis": True, "message": "Code incorrect ou expiré."})
        user.totp_last_step = pas

    jeton, csrf = nouveau_jeton(), nouveau_jeton()
    db.add(UserSession(user_id=user.id, token_hash=empreinte(jeton), csrf_token=csrf, ip=ip,
                       user_agent=(request.headers.get("user-agent") or "")[:300],
                       expires_at=maintenant + timedelta(days=settings.session_max_days)))
    db.add(LoginAttempt(username=username, ip=ip, succeeded=True))
    user.last_login_at = maintenant
    journaliser(db, "connexion", user_id=user.id, ip=ip, entite=user)
    db.commit()
    _poser_cookie(response, jeton)
    return _session_out(user, csrf)


@protege.get("/session", response_model=SessionOut)
def session_courante(ctx: Contexte = Depends(contexte)):
    return _session_out(ctx.user, ctx.session.csrf_token)


@protege.post("/logout", status_code=204)
def logout(response: Response, ctx: Contexte = Depends(contexte)):
    ctx.session.revoked_at = datetime.now(UTC)
    journaliser(ctx.db, "deconnexion", **ctx.journal(), entite=ctx.user)
    ctx.db.commit()
    response.delete_cookie(get_settings().cookie_name, path="/", secure=get_settings().is_production,
                           httponly=True, samesite="strict")


@protege.post("/mot-de-passe", status_code=204)
def changer_mot_de_passe(donnees: ChangementMotDePasse, ctx: Contexte = Depends(contexte)):
    if not verifier(ctx.user.password_hash, donnees.actuel):
        journaliser(ctx.db, "mot_de_passe_echec", **ctx.journal(), entite=ctx.user)
        ctx.db.commit()
        raise HTTPException(400, "Mot de passe actuel incorrect.")
    if probleme := probleme_mot_de_passe(donnees.nouveau, ctx.user.username):
        raise HTTPException(422, probleme)
    ctx.user.password_hash = hacher(donnees.nouveau)
    # Toutes les autres sessions sont fermées
    ctx.db.execute(update(UserSession).where(UserSession.user_id == ctx.user.id, UserSession.id != ctx.session.id,
                                             UserSession.revoked_at.is_(None)).values(revoked_at=datetime.now(UTC)))
    journaliser(ctx.db, "mot_de_passe_change", **ctx.journal(), entite=ctx.user)
    ctx.db.commit()

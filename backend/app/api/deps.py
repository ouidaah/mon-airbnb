"""Contrôles communs à toutes les routes protégées : session valide, puis jeton CSRF pour les modifications."""

import hmac
import ipaddress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_session
from app.core.security import empreinte
from app.models import AppUser, UserSession

METHODES_SURES = {"GET", "HEAD", "OPTIONS"}


@dataclass
class Contexte:
    """Utilisateur connecté et informations de la requête, transmis aux routes."""

    db: Session
    user: AppUser
    session: UserSession
    ip: str | None

    def journal(self) -> dict:
        return {"user_id": self.user.id, "ip": self.ip}


def adresse_ip(request: Request) -> str | None:
    # X-Real-IP est écrasé par le Nginx de l'hôte avec l'adresse réelle : il ne peut pas être falsifié en production
    brute = request.headers.get("x-real-ip") or (request.client.host if request.client else None)
    try:
        return str(ipaddress.ip_address(brute)) if brute else None
    except ValueError:
        return None


def contexte(request: Request, db: Session = Depends(get_session)) -> Contexte:
    settings = get_settings()
    jeton = request.cookies.get(settings.cookie_name)
    non_connecte = HTTPException(401, "Session absente ou expirée. Veuillez vous reconnecter.")
    if not jeton:
        raise non_connecte
    maintenant = datetime.now(UTC)
    ligne = db.execute(
        select(UserSession, AppUser).join(AppUser, AppUser.id == UserSession.user_id)
        .where(UserSession.token_hash == empreinte(jeton))
    ).first()
    if ligne is None:
        raise non_connecte
    session_utilisateur, user = ligne
    inactive_depuis = maintenant - session_utilisateur.last_seen_at
    if (session_utilisateur.revoked_at is not None or session_utilisateur.expires_at <= maintenant
            or inactive_depuis > timedelta(minutes=settings.session_idle_minutes) or not user.is_active):
        raise non_connecte

    if request.method not in METHODES_SURES:
        recu = request.headers.get("x-csrf-token", "")
        if not hmac.compare_digest(recu, session_utilisateur.csrf_token):
            raise HTTPException(403, "Jeton de sécurité (CSRF) absent ou invalide. Rechargez la page.")

    if inactive_depuis > timedelta(seconds=60):  # limite les écritures
        session_utilisateur.last_seen_at = maintenant
        db.commit()
    return Contexte(db=db, user=user, session=session_utilisateur, ip=adresse_ip(request))

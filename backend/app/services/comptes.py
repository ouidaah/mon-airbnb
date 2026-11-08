"""Comptes lecteurs (Sprint 9) : cabinet d'audit ou comptable, en lecture seule, avec expiration (D32), sans
double authentification (D31 révisée le 27/10/2026). Utilisé par l'écran « Accès du cabinet » et par la ligne de
commande."""

import re
import secrets
from datetime import UTC, date, datetime, time, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.security import hacher
from app.models import AppUser, UserSession
from app.services.audit import journaliser

DUREE_MAXIMALE_JOURS = 366  # D32 : accès limité à la mission, prolongeable
COTONOU = timezone(timedelta(hours=1))
PREFIXE_RESERVE = "ancien-lecteur-"  # marque les lecteurs d'une descente de migration (0012)
FORMAT_IDENTIFIANT = re.compile(r"^[a-z0-9][a-z0-9._-]{2,63}$")
ALPHABET_MOT_DE_PASSE = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sans caractères ambigus


class CompteRefuse(ValueError):
    """Demande invalide : le message est destiné à l'utilisateur."""


def fin_d_acces(dernier_jour: date) -> datetime:
    """Dernier jour d'accès inclus → instant de fin (minuit suivant à Cotonou), dans la limite d'un an."""
    fin = datetime.combine(dernier_jour + timedelta(days=1), time(), COTONOU)
    maintenant = datetime.now(UTC)
    if fin <= maintenant:
        raise CompteRefuse("La date de fin d'accès doit être dans le futur.")
    if fin > maintenant + timedelta(days=DUREE_MAXIMALE_JOURS):
        raise CompteRefuse("L'accès d'un cabinet est limité à un an ; il pourra être prolongé.")
    return fin


def dernier_jour(user: AppUser) -> date | None:
    return (user.expires_at.astimezone(COTONOU) - timedelta(seconds=1)).date() if user.expires_at else None


def generer_mot_de_passe() -> str:
    """4 groupes de 5 caractères (≈ 115 bits), faciles à dicter : « Kp7mq-… »."""
    return "-".join("".join(secrets.choice(ALPHABET_MOT_DE_PASSE) for _ in range(5)) for _ in range(4))


def creer_lecteur(db: Session, username: str, mot_de_passe: str, dernier: date, organisation: str | None,
                  **journal) -> AppUser:
    username = username.strip().lower()
    if not FORMAT_IDENTIFIANT.match(username) or username.startswith(PREFIXE_RESERVE):
        raise CompteRefuse("Identifiant : 3 à 64 caractères, lettres minuscules, chiffres, point, tiret ou souligné.")
    if db.scalar(select(AppUser.id).where(AppUser.username == username)):
        raise CompteRefuse(f"Le compte « {username} » existe déjà.")
    fin = fin_d_acces(dernier)
    user = AppUser(username=username, password_hash=hacher(mot_de_passe), role="lecteur", expires_at=fin,
                   organisation=(organisation or "").strip()[:120] or None)
    db.add(user)
    db.flush()
    journaliser(db, "lecteur_cree", entite=user, **journal,
                apres={"username": username, "organisation": user.organisation, "dernier_jour": dernier.isoformat()})
    return user


def prolonger(db: Session, user: AppUser, dernier: date, **journal) -> None:
    fin = fin_d_acces(dernier)
    avant = dernier_jour(user)
    user.expires_at = fin
    journaliser(db, "lecteur_prolonge", entite=user, **journal,
                avant={"dernier_jour": avant.isoformat() if avant else None},
                apres={"dernier_jour": dernier.isoformat()})


def revoquer(db: Session, user: AppUser, **journal) -> None:
    user.is_active = False
    db.execute(update(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
               .values(revoked_at=datetime.now(UTC)))
    journaliser(db, "lecteur_revoque", entite=user, **journal)


def reactiver(db: Session, user: AppUser, mot_de_passe: str, dernier: date, **journal) -> None:
    """Nouveau mot de passe et nouvelle date de fin : rouvre un accès révoqué ou expiré, ou remplace un mot de passe
    perdu. L'ancien mot de passe ne fonctionne plus et les sessions ouvertes sont fermées."""
    fin = fin_d_acces(dernier)
    etait_actif = actif(user)
    user.password_hash = hacher(mot_de_passe)
    user.is_active = True
    user.expires_at = fin
    db.execute(update(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
               .values(revoked_at=datetime.now(UTC)))
    journaliser(db, "lecteur_nouveau_mot_de_passe" if etait_actif else "lecteur_reactive", entite=user, **journal,
                apres={"dernier_jour": dernier.isoformat()})


def lecteur(db: Session, *, username: str | None = None, user_id: int | None = None) -> AppUser | None:
    requete = select(AppUser).where(AppUser.role == "lecteur")
    requete = requete.where(AppUser.id == user_id) if user_id is not None else \
        requete.where(AppUser.username == (username or "").strip().lower())
    return db.scalar(requete)


def actif(user: AppUser) -> bool:
    return user.is_active and (user.expires_at is None or user.expires_at > datetime.now(UTC))

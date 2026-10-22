"""Mots de passe (Argon2id) et jetons de session. Aucun secret n'est stocké en clair."""

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()  # Argon2id, paramètres recommandés par la bibliothèque
# Hash factice : vérifié quand l'identifiant n'existe pas, pour que la durée de réponse ne le révèle pas
_HASH_FACTICE = _hasher.hash(secrets.token_urlsafe(32))

LONGUEUR_MINIMALE = 12
MOTS_DE_PASSE_COURANTS = {
    "motdepasse123", "motdepasse1234", "azertyuiop123", "password1234", "123456789012", "qwertyuiop123",
    "monairbnb2026", "airbnbzogbo12", "cotonou123456", "benin12345678",
}


def hacher(mot_de_passe: str) -> str:
    return _hasher.hash(mot_de_passe)


def verifier(hash_stocke: str | None, mot_de_passe: str) -> bool:
    try:
        return _hasher.verify(hash_stocke or _HASH_FACTICE, mot_de_passe) and hash_stocke is not None
    except (VerificationError, InvalidHashError):
        return False


def probleme_mot_de_passe(mot_de_passe: str, identifiant: str = "") -> str | None:
    """Politique : 12 caractères minimum, pas un mot de passe courant, différent de l'identifiant."""
    if len(mot_de_passe) < LONGUEUR_MINIMALE:
        return f"Le mot de passe doit contenir au moins {LONGUEUR_MINIMALE} caractères."
    if mot_de_passe.lower() in MOTS_DE_PASSE_COURANTS or len(set(mot_de_passe)) < 5:
        return "Ce mot de passe est trop courant ou trop simple."
    if identifiant and identifiant.lower() in mot_de_passe.lower():
        return "Le mot de passe ne doit pas contenir l'identifiant."
    return None


def nouveau_jeton() -> str:
    return secrets.token_urlsafe(32)  # 256 bits


def empreinte(jeton: str) -> str:
    return hashlib.sha256(jeton.encode()).hexdigest()

"""Double authentification TOTP (RFC 6238 : 6 chiffres, pas de 30 s, SHA-1), compatible avec les applications
Authenticator. Exigée pour les comptes lecteurs (D31). Le secret est chiffré en base, jamais renvoyé par l'API."""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

PAS_SECONDES = 30
FENETRE = 1  # tolère un pas d'avance ou de retard (décalage d'horloge du téléphone)


def _fernet() -> Fernet:
    cle = hashlib.sha256(f"monairbnb-totp:{get_settings().secret_key}".encode()).digest()
    return Fernet(base64.urlsafe_b64encode(cle))


def nouveau_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def chiffrer(secret: str) -> str:
    return _fernet().encrypt(secret.encode()).decode()


def dechiffrer(jeton: str) -> str | None:
    try:
        return _fernet().decrypt(jeton.encode()).decode()
    except InvalidToken:
        return None


def code(secret: str, pas: int) -> str:
    condensat = hmac.new(base64.b32decode(secret), struct.pack(">Q", pas), hashlib.sha1).digest()
    decalage = condensat[-1] & 0x0F
    valeur = struct.unpack(">I", condensat[decalage:decalage + 4])[0] & 0x7FFFFFFF
    return f"{valeur % 1_000_000:06d}"


def pas_courant(instant: float | None = None) -> int:
    return int((time.time() if instant is None else instant) // PAS_SECONDES)


def verifier(secret: str, saisi: str, dernier_pas: int | None, instant: float | None = None) -> int | None:
    """Pas de temps du code s'il est valide et pas encore utilisé, sinon None (un code ne sert qu'une fois)."""
    saisi = "".join(saisi.split())
    if len(saisi) != 6 or not saisi.isdigit():
        return None
    courant = pas_courant(instant)
    for pas in range(courant - FENETRE, courant + FENETRE + 1):
        if (dernier_pas is None or pas > dernier_pas) and hmac.compare_digest(code(secret, pas), saisi):
            return pas
    return None


def lien_application(secret: str, identifiant: str) -> str:
    """Lien otpauth:// à saisir (ou à transformer en QR code) dans l'application Authenticator."""
    return (f"otpauth://totp/{quote('Mon Airbnb')}:{quote(identifiant)}?secret={secret}"
            f"&issuer={quote('Mon Airbnb')}&digits=6&period={PAS_SECONDES}")

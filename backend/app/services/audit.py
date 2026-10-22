"""Journal des actions sensibles (table audit_log, en ajout seul)."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.models import AuditLog

CHAMPS_EXCLUS = {"password_hash", "token_hash", "csrf_token"}


def instantane(objet) -> dict:
    """État d'un objet ORM, sérialisable en JSON (montants et dates en texte, secrets exclus)."""
    etat = {}
    for colonne in inspect(objet).mapper.column_attrs:
        if colonne.key in CHAMPS_EXCLUS:
            continue
        valeur = getattr(objet, colonne.key)
        if isinstance(valeur, Decimal | date | datetime):
            valeur = str(valeur)
        etat[colonne.key] = valeur
    return etat


def differences(avant: dict, apres: dict) -> tuple[dict, dict]:
    cles = [k for k in apres if avant.get(k) != apres.get(k) and k not in {"updated_at", "version"}]
    return {k: avant.get(k) for k in cles}, {k: apres.get(k) for k in cles}


def journaliser(session: Session, action: str, *, user_id: int | None = None, ip: str | None = None,
                entite=None, entity_type: str | None = None, entity_id: int | None = None,
                avant: dict | None = None, apres: dict | None = None) -> None:
    if entite is not None:
        entity_type = entity_type or entite.__tablename__
        entity_id = entity_id or entite.id
    session.add(AuditLog(user_id=user_id, ip=ip, action=action, entity_type=entity_type, entity_id=entity_id,
                         before=avant, after=apres))

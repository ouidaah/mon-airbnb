"""Contrat de conciergerie : conditions en vigueur à une date donnée (aucune valeur contractuelle dans le code)."""

from datetime import date

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import ContractTerms, ManagementContract
from app.services.audit import instantane, journaliser
from app.services.comptes_rendus import logement


def contrat(db: Session) -> ManagementContract | None:
    return db.scalar(select(ManagementContract).where(ManagementContract.property_id == logement(db).id)
                     .order_by(ManagementContract.id.desc()))


def conditions_au(db: Session, jour: date) -> ContractTerms | None:
    """Conditions applicables au jour donné (None si aucun contrat ou date antérieure au contrat)."""
    c = contrat(db)
    if c is None:
        return None
    return db.scalar(select(ContractTerms).where(
        ContractTerms.contract_id == c.id, ContractTerms.effective_from <= jour,
        (ContractTerms.effective_to.is_(None)) | (ContractTerms.effective_to > jour)))


def conditions_applicables(db: Session, jour: date) -> ContractTerms | None:
    """Comme conditions_au, mais une date antérieure au contrat prend la première version (période d'installation)."""
    trouvees = conditions_au(db, jour)
    if trouvees is None and (c := contrat(db)) is not None:
        trouvees = db.scalar(select(ContractTerms).where(ContractTerms.contract_id == c.id)
                             .order_by(ContractTerms.effective_from))
    return trouvees


def historique(db: Session) -> list[ContractTerms]:
    c = contrat(db)
    if c is None:
        return []
    return list(db.scalars(select(ContractTerms).where(ContractTerms.contract_id == c.id)
                           .order_by(ContractTerms.effective_from.desc())))


def nouvelle_version(db: Session, valeurs: dict, *, user_id=None, ip=None) -> ContractTerms:
    """Crée une version à partir de effective_from et clôt la version en cours ; le passé n'est pas modifié."""
    c = contrat(db)
    if c is None:
        raise HTTPException(409, "Aucun contrat enregistré.")
    debut: date = valeurs["effective_from"]
    en_cours = db.scalar(select(ContractTerms).where(ContractTerms.contract_id == c.id,
                                                     ContractTerms.effective_to.is_(None)))
    if en_cours and debut <= en_cours.effective_from:
        raise HTTPException(422, f"La nouvelle version doit prendre effet après le {en_cours.effective_from:%d/%m/%Y} "
                                 "(début de la version en cours) : le passé n'est jamais réécrit.")
    if en_cours:
        en_cours.effective_to = debut
    version = ContractTerms(contract_id=c.id, **valeurs)
    db.add(version)
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409, "Cette version chevauche une version existante.") from None
    journaliser(db, "contrat_nouvelle_version", user_id=user_id, ip=ip, entite=version, apres=instantane(version))
    return version


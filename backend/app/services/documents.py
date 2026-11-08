"""Stockage des justificatifs : contrôle du type réel (signature binaire), taille, dédoublonnage SHA-256."""

import hashlib
import uuid
from pathlib import Path

from sqlalchemy import event, select
from sqlalchemy.orm import Session, SessionTransaction

from app.core.config import get_settings
from app.models import Document

# Signatures binaires acceptées : le contenu doit correspondre, l'extension ne suffit pas
SIGNATURES = {
    b"%PDF-": ("application/pdf", ".pdf"),
    b"\xff\xd8\xff": ("image/jpeg", ".jpg"),
    b"\x89PNG\r\n\x1a\n": ("image/png", ".png"),
}
EXTENSIONS = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
TYPES = {"facture", "recu", "releve", "contrat", "rapport_conciergerie", "capture_presence", "autre"}


CLE_EN_ATTENTE = "justificatifs_ecrits"  # fichiers écrits par la transaction en cours, pas encore validés


def _suivre(db: Session, chemin: Path) -> None:
    """Le fichier est écrit avant la ligne en base : si la transaction n'est pas validée (erreur, annulation),
    il est supprimé, pour ne jamais laisser de fichier que rien ne référence."""
    if CLE_EN_ATTENTE not in db.info:
        db.info[CLE_EN_ATTENTE] = []

        @event.listens_for(db, "after_commit")
        def _valide(session: Session) -> None:
            session.info[CLE_EN_ATTENTE].clear()

        @event.listens_for(db, "after_transaction_end")
        def _fin(session: Session, transaction: SessionTransaction) -> None:
            if transaction.parent is None:  # transaction principale (pas un savepoint)
                for fichier in session.info[CLE_EN_ATTENTE]:
                    fichier.unlink(missing_ok=True)
                session.info[CLE_EN_ATTENTE].clear()
    db.info[CLE_EN_ATTENTE].append(chemin)


def controler_stockage(db: Session) -> tuple[list[Path], list[str]]:
    """(fichiers du stockage qu'aucun justificatif ne référence, clés de justificatifs dont le fichier manque)."""
    racine = Path(get_settings().documents_dir)
    connues = set(db.scalars(select(Document.storage_key)))
    presents = {f.relative_to(racine).as_posix(): f for f in racine.rglob("*")
                if f.is_file() and "corbeille" not in f.relative_to(racine).parts}
    return sorted(f for cle, f in presents.items() if cle not in connues), sorted(connues - presents.keys())


class JustificatifRefuse(ValueError):
    def __init__(self, statut: int, message: str):
        super().__init__(message)
        self.statut = statut


def enregistrer(db: Session, contenu: bytes, nom_fichier: str, kind: str = "facture") -> tuple[Document, bool]:
    """Renvoie (document, déjà_présent). Un fichier identique n'est stocké qu'une fois."""
    settings = get_settings()
    if len(contenu) > settings.upload_max_bytes:
        limite = settings.upload_max_bytes // 1024 // 1024
        raise JustificatifRefuse(413, f"Fichier trop volumineux ({limite} Mo maximum).")
    if not contenu:
        raise JustificatifRefuse(422, "Fichier vide.")
    detecte = next((v for sig, v in SIGNATURES.items() if contenu.startswith(sig)), None)
    if detecte is None or EXTENSIONS.get(Path(nom_fichier).suffix.lower()) != detecte[0]:
        raise JustificatifRefuse(415, "Type de fichier refusé : seuls les PDF, JPG et PNG authentiques sont acceptés.")
    if kind not in TYPES:
        raise JustificatifRefuse(422, "Type de justificatif inconnu.")

    empreinte = hashlib.sha256(contenu).hexdigest()
    existant = db.scalar(select(Document).where(Document.sha256 == empreinte))
    if existant:
        return existant, True
    cle = f"{empreinte[:2]}/{uuid.uuid4().hex}{detecte[1]}"
    chemin = Path(settings.documents_dir) / cle
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(contenu)
    _suivre(db, chemin)
    document = Document(sha256=empreinte, original_filename=nom_fichier[:255], storage_key=cle,
                        mime_type=detecte[0], size_bytes=len(contenu), kind=kind)
    db.add(document)
    db.flush()
    return document, False

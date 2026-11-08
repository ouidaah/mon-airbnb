"""Justificatifs : aucun fichier orphelin après une transaction annulée ; contrôle du stockage (troisième revue)."""

from pathlib import Path

from sqlalchemy.orm import Session

from app import cli
from app.core.config import get_settings
from app.services import documents
from tests.conftest import besoin_db

pytestmark = besoin_db
PDF = b"%PDF-1.4 justificatif de test"


def _fichiers() -> list[Path]:
    racine = Path(get_settings().documents_dir)
    return [f for f in racine.rglob("*") if f.is_file()] if racine.exists() else []


def test_transaction_annulee_sans_fichier_orphelin(db_vide):
    with Session(db_vide) as db:
        documents.enregistrer(db, PDF, "facture.pdf")
        assert len(_fichiers()) == 1
        db.rollback()
    assert _fichiers() == []

    with Session(db_vide) as db:  # fermée sans validation : même effet
        documents.enregistrer(db, PDF + b"2", "facture.pdf")
    assert _fichiers() == []


def test_transaction_validee_fichier_conserve(db_vide):
    with Session(db_vide) as db:
        documents.enregistrer(db, PDF, "facture.pdf")
        db.commit()
        documents.enregistrer(db, PDF + b"3", "autre.pdf")  # transaction suivante, annulée
        db.rollback()
    assert len(_fichiers()) == 1


def test_controle_du_stockage(db_vide, capsys):
    with Session(db_vide) as db:
        document, _ = documents.enregistrer(db, PDF, "facture.pdf")
        db.commit()
        cle = document.storage_key
    racine = Path(get_settings().documents_dir)
    (racine / "ab").mkdir(parents=True, exist_ok=True)
    (racine / "ab" / "perdu.pdf").write_bytes(PDF)
    assert cli.main(["verifier-justificatifs", "--corbeille"]) == 0
    assert "orphelin : ab/perdu.pdf" in capsys.readouterr().out
    assert (racine / "corbeille" / "ab" / "perdu.pdf").exists() and not (racine / "ab" / "perdu.pdf").exists()
    (racine / cle).unlink()
    assert cli.main(["verifier-justificatifs"]) == 1
    assert f"MANQUANT : {cle}" in capsys.readouterr().out

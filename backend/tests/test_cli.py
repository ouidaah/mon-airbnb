"""Commande create-admin : saisie masquée simulée (getpass), un seul compte, réinitialisation."""

from sqlalchemy import text

from app import cli
from tests.conftest import besoin_db

pytestmark = besoin_db


def _saisies(monkeypatch, *valeurs):
    file = list(valeurs)
    monkeypatch.setattr(cli.getpass, "getpass", lambda invite="": file.pop(0))


def test_creation_puis_refus_d_un_second_compte(db_vide, monkeypatch, capsys):
    _saisies(monkeypatch, "court", "Mot-de-passe-solide-2026", "Mot-de-passe-solide-2026")
    assert cli.main(["create-admin", "--username", "Proprietaire"]) == 0
    sortie = capsys.readouterr()
    assert "12 caractères" in sortie.err and "créé" in sortie.out
    with db_vide.connect() as c:
        assert c.execute(text("SELECT username, password_hash LIKE '$argon2id$%' FROM app_user")).one() == (
            "proprietaire", True)
        assert c.execute(text("SELECT action FROM audit_log")).scalars().all() == ["compte_cree_cli"]
    assert cli.main(["create-admin", "--username", "autre"]) == 1
    assert "existe déjà" in capsys.readouterr().err


def test_reinitialisation_ferme_les_sessions(connecte, db_vide, monkeypatch):
    _saisies(monkeypatch, "Nouveau-mot-de-passe-2026", "Nouveau-mot-de-passe-2026")
    assert cli.main(["create-admin", "--username", "proprietaire", "--reset-password"]) == 0
    assert connecte.get("/api/logement").status_code == 401


def test_confirmation_differente_refusee_trois_fois(db_vide, monkeypatch):
    _saisies(monkeypatch, *["Mot-de-passe-solide-2026", "different"] * 3)
    assert cli.main(["create-admin", "--username", "proprietaire"]) == 1

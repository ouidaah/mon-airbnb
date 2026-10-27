"""Base des tests de bout en bout (Playwright) : base vide migrée, compte de test, historique anonymisé.

    DATABASE_URL=… E2E_MOT_DE_PASSE=… python -m tests.preparer_e2e

Destructif : à n'utiliser que sur une base dédiée aux tests (le nom de la base doit contenir « e2e » ou « test »).
"""

import base64
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from alembic import command
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from tests.conftest import alembic_config

DONNEES = Path(__file__).parent / "data"
# Clé TOTP du compte lecteur de test, dérivée d'un texte connu de frontend/e2e/lecteur.spec.ts (base de test uniquement)
CLE_TOTP_LECTEUR = b"cle-totp-cabinet-e2e"


def main() -> int:
    url = os.environ["DATABASE_URL"]
    if not any(mot in (make_url(url).database or "") for mot in ("e2e", "test")):
        print("Refus : la base doit être une base de test (nom contenant « e2e » ou « test »).", file=sys.stderr)
        return 1
    command.downgrade(alembic_config(), "base")
    command.upgrade(alembic_config(), "head")

    from app.core import totp
    from app.core.db import get_engine
    from app.core.security import hacher
    from app.models import AppUser
    from app.services.comptes_rendus import importer_historique

    with Session(get_engine()) as db:
        db.add(AppUser(username="proprietaire", password_hash=hacher(os.environ["E2E_MOT_DE_PASSE"])))
        # Compte lecteur du parcours « cabinet » (Sprint 9) : secret TOTP de test, connu de frontend/e2e/lecteur.spec.ts
        db.add(AppUser(username="cabinet", password_hash=hacher(os.environ["E2E_MOT_DE_PASSE"]), role="lecteur",
                       organisation="Cabinet de test", expires_at=datetime.now(UTC) + timedelta(days=30),
                       totp_secret_chiffre=totp.chiffrer(base64.b32encode(CLE_TOTP_LECTEUR).decode())))
        importer_historique(db, (DONNEES / "comptes_rendus_kevin_group.json").read_text("utf-8"))
        db.commit()
    print("Base de bout en bout prête.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

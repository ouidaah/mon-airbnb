"""Comptes lecteurs sans double authentification (décision du propriétaire du 27/10/2026, D31 révisée).

La clé TOTP et le dernier pas utilisé sont supprimés ; un lecteur garde une date d'expiration obligatoire.

Revision ID: 0013
Revises: 0012
Create Date: 2026-10-27
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(op.f("ck_app_user_lecteur_encadre"), "app_user", type_="check")
    op.create_check_constraint("lecteur_encadre", "app_user", "role = 'proprietaire' OR expires_at IS NOT NULL")
    op.drop_column("app_user", "totp_last_step")
    op.drop_column("app_user", "totp_secret_chiffre")


def downgrade() -> None:
    # Colonnes rétablies vides : la version 0012 ne demande le code qu'aux comptes qui ont une clé
    op.add_column("app_user", sa.Column("totp_secret_chiffre", sa.Text))
    op.add_column("app_user", sa.Column("totp_last_step", sa.BigInteger))
    # Contrainte de 0012 rétablie pour les nouveaux comptes. NOT VALID : les lecteurs créés sans clé depuis 0013
    # sont conservés (la contrainte validée refuserait de se créer tant qu'ils existent)
    op.drop_constraint(op.f("ck_app_user_lecteur_encadre"), "app_user", type_="check")
    op.execute("ALTER TABLE app_user ADD CONSTRAINT ck_app_user_lecteur_encadre CHECK (role = 'proprietaire' OR "
               "(expires_at IS NOT NULL AND totp_secret_chiffre IS NOT NULL)) NOT VALID")

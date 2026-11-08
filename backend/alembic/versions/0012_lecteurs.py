"""Comptes en lecture seule pour un cabinet d'audit ou comptable (Sprint 9, D29 à D32).

Un lecteur a toujours une date d'expiration et une double authentification (TOTP, secret chiffré).

Revision ID: 0012
Revises: 0011
Create Date: 2026-10-27
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("app_user", sa.Column("role", sa.String(12), nullable=False, server_default="proprietaire"))
    op.add_column("app_user", sa.Column("expires_at", sa.DateTime(timezone=True)))
    op.add_column("app_user", sa.Column("totp_secret_chiffre", sa.Text))  # secret : jamais renvoyé par l'API
    op.add_column("app_user", sa.Column("totp_last_step", sa.BigInteger))  # un code ne sert qu'une fois
    op.add_column("app_user", sa.Column("organisation", sa.String(120)))
    op.create_check_constraint("role", "app_user", "role IN ('proprietaire', 'lecteur')")
    op.create_check_constraint(
        "lecteur_encadre", "app_user",
        "role = 'proprietaire' OR (expires_at IS NOT NULL AND totp_secret_chiffre IS NOT NULL)")


def downgrade() -> None:
    # Le journal (en ajout seul) référence les comptes : les lecteurs ne sont pas supprimés mais rendus inutilisables,
    # sinon, sans la colonne « role », ils deviendraient des comptes aux pleins droits.
    # Contrainte retirée d'abord : après une descente de 0013 elle est NOT VALID, mais toujours vérifiée à l'UPDATE
    op.drop_constraint(op.f("ck_app_user_lecteur_encadre"), "app_user", type_="check")
    op.execute("UPDATE user_session SET revoked_at = now() WHERE revoked_at IS NULL "
               "AND user_id IN (SELECT id FROM app_user WHERE role = 'lecteur')")
    op.execute("UPDATE app_user SET is_active = false, password_hash = '!' WHERE role = 'lecteur'")
    op.drop_constraint(op.f("ck_app_user_role"), "app_user", type_="check")
    for colonne in ("organisation", "totp_last_step", "totp_secret_chiffre", "expires_at", "role"):
        op.drop_column("app_user", colonne)

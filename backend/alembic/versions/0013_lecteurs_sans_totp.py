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
    op.add_column("app_user", sa.Column("totp_secret_chiffre", sa.Text))
    op.add_column("app_user", sa.Column("totp_last_step", sa.BigInteger))
    # Les lecteurs créés sans clé depuis 0013 ne respectent pas la contrainte de 0012. Ils sont conformés avant
    # qu'elle soit rétablie, et désactivés : une clé factice « ! » ne correspond à aucun code. Une contrainte
    # NOT VALID ne suffirait pas : PostgreSQL la vérifie à chaque UPDATE, la connexion (last_login_at) échouerait.
    # Après remontée, l'accès se rouvre par « Réactiver » (Plus → Accès du cabinet).
    op.drop_constraint(op.f("ck_app_user_lecteur_encadre"), "app_user", type_="check")
    op.execute("UPDATE user_session SET revoked_at = now() WHERE revoked_at IS NULL "
               "AND user_id IN (SELECT id FROM app_user WHERE role = 'lecteur')")
    op.execute("UPDATE app_user SET is_active = false, totp_secret_chiffre = '!' "
               "WHERE role = 'lecteur' AND totp_secret_chiffre IS NULL")
    op.create_check_constraint("lecteur_encadre", "app_user",
                               "role = 'proprietaire' OR (expires_at IS NOT NULL AND totp_secret_chiffre IS NOT NULL)")

"""Loyer déduit du bénéfice servant de base à la commission (précision du propriétaire du 23/10/2026).

Le loyer et les charges locatives sont des charges de l'appartement (article 5 du contrat : la conciergerie est chargée
du « règlement de toutes les charges, fixes comme variables ») ; la conciergerie en a connaissance depuis la signature.
La version de conditions du 05/09/2025 est donc précisée (et non remplacée par un avenant). Le report des déficits
n'est pas prévu au contrat : il n'est pas appliqué (la variante avec report est seulement affichée).

Revision ID: 0009
Revises: 0008
Create Date: 2026-10-23
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("contract_terms", sa.Column("rent_deducted", sa.Boolean, nullable=False, server_default=sa.false()))
    op.execute("""
        UPDATE contract_terms SET rent_deducted = true,
            change_reason = change_reason || ' Précision du propriétaire (23/10/2026) : le loyer et les charges '
                            || 'locatives font partie des charges de l''appartement depuis la signature ; ils sont '
                            || 'déduits du bénéfice servant de base à la commission.'
        WHERE effective_from = DATE '2025-09-05'
    """)


def downgrade() -> None:
    op.drop_column("contract_terms", "rent_deducted")

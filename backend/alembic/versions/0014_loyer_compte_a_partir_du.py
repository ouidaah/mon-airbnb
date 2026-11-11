"""Loyer compté à partir du 05/11/2025 ; le loyer d'octobre 2025 rejoint l'investissement (accord du 11/11/2026).

La conciergerie range le loyer payé avant l'exploitation dans l'investissement de départ. Le propriétaire accepte pour
le loyer et les charges d'octobre 2025 (premier point, du 06/10 au 05/11/2025 : 337 500 FCFA), qui s'ajoutent à la
valeur de l'investissement (10 607 130 + 337 500 = 10 944 630) ; à partir du 05/11/2025, le loyer entre dans les
charges de chaque point. La version de conditions du 05/09/2025 est précisée, comme en 0009.

Revision ID: 0014
Revises: 0013
Create Date: 2026-11-11
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

MOTIF = (" Accord du 11/11/2026 : le loyer et les charges d''octobre 2025 (337 500 FCFA) font partie de "
         "l''investissement, porté à 10 944 630 FCFA ; le loyer est déduit du bénéfice à partir du 05/11/2025.")


def upgrade() -> None:
    op.add_column("contract_terms", sa.Column("rent_counted_from", sa.Date))
    op.execute(f"""
        UPDATE contract_terms SET rent_counted_from = DATE '2025-11-05', investment_value = 10944630,
            change_reason = change_reason || '{MOTIF}'
        WHERE effective_from = DATE '2025-09-05' AND investment_value = 10607130
    """)


def downgrade() -> None:
    op.execute(f"""
        UPDATE contract_terms SET investment_value = 10607130, change_reason = replace(change_reason, '{MOTIF}', '')
        WHERE effective_from = DATE '2025-09-05' AND rent_counted_from = DATE '2025-11-05'
    """)
    op.drop_column("contract_terms", "rent_counted_from")

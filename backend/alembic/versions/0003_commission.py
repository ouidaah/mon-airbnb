"""Commission de la conciergerie enregistrée comme dépense de chaque compte rendu (décision D9).

- concierge_statement.commission_expense_id : la dépense « commission » générée pour le compte rendu ;
- dépenses générées pour les comptes rendus déjà saisis (commission annoncée) ;
- périodes couvertes des dépenses de compte rendu : fin INCLUSE. Les comptes rendus se suivent
  (06/10 → 05/11, puis 05/11 → 05/12) : le jour de jonction appartient à la période suivante.

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

CATEGORIE = "(SELECT id FROM expense_category WHERE system_key = 'commission_conciergerie')"


def upgrade() -> None:
    op.add_column("concierge_statement", sa.Column(
        "commission_expense_id", sa.BigInteger,
        sa.ForeignKey("expense.id", name="fk_concierge_statement_commission_expense_id_expense")))
    op.execute("UPDATE expense SET service_period_end = service_period_end - 1 "
               "WHERE origin = 'compte_rendu' AND service_period_end > service_period_start")
    op.execute(f"""
        INSERT INTO expense (property_id, category_id, supplier_id, label, expense_date, payment_date,
                             service_period_start, service_period_end, amount_total, currency, payment_method,
                             status, statement_id, origin, comments)
        SELECT s.property_id, {CATEGORIE}, s.supplier_id, 'Commission conciergerie – compte rendu n°' || s.number,
               s.period_end, s.period_end, s.period_start, s.period_end - 1, s.declared_commission, s.currency,
               'retenu_sur_reversement', 'paye', s.id, 'compte_rendu',
               'Commission annoncée dans le compte rendu (article 6 du contrat : 20 % du bénéfice).'
        FROM concierge_statement s
        WHERE s.declared_commission > 0 AND s.commission_expense_id IS NULL
    """)
    op.execute(f"""
        UPDATE concierge_statement s SET commission_expense_id = e.id
        FROM expense e WHERE e.statement_id = s.id AND e.category_id = {CATEGORIE} AND e.origin = 'compte_rendu'
          AND e.label LIKE 'Commission conciergerie%'
    """)


def downgrade() -> None:
    op.execute("UPDATE concierge_statement SET commission_expense_id = NULL")
    op.execute(f"DELETE FROM expense WHERE category_id = {CATEGORIE} AND origin = 'compte_rendu' "
               "AND label LIKE 'Commission conciergerie – compte rendu n°%'")
    op.drop_column("concierge_statement", "commission_expense_id")
    op.execute("UPDATE expense SET service_period_end = service_period_end + 1 WHERE origin = 'compte_rendu'")

"""Sprint 5 : contrat de conciergerie paramétré (conditions versionnées) et registre des anomalies.

- management_contract / contract_terms : plus aucune condition contractuelle dans le code. Une modification crée une
  nouvelle version avec date d'effet ; les versions ne se chevauchent pas (contrainte d'exclusion).
  Reprise : contrat KEVIN GROUP du 05/09/2025 (article 6 : 20 % du bénéfice ; article 8 : 10 607 130 FCFA ;
  article 5 : compte rendu sous 30 à 45 jours ; aucun seuil d'accord préalable ni tarif de ménage convenu).
- anomaly : registre unique des anomalies détectées, rejouable sans doublon (empreinte), avec cycle de traitement.

Revision ID: 0008
Revises: 0007
Create Date: 2026-10-22
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

MONTANT = sa.Numeric(14, 2)


def upgrade() -> None:
    op.create_table(
        "management_contract",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("property_id", sa.BigInteger, sa.ForeignKey("property.id"), nullable=False),
        sa.Column("supplier_id", sa.BigInteger, sa.ForeignKey("supplier.id"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("signed_on", sa.Date),
        sa.Column("ended_on", sa.Date),
        sa.Column("document_id", sa.BigInteger, sa.ForeignKey("document.id")),
        sa.Column("notes", sa.Text),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "contract_terms",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("contract_id", sa.BigInteger, sa.ForeignKey("management_contract.id"), nullable=False),
        sa.Column("effective_from", sa.Date, nullable=False),
        sa.Column("effective_to", sa.Date),  # exclue ; vide = en vigueur
        sa.Column("commission_rate", sa.Numeric(6, 4), nullable=False),
        sa.Column("commission_base", sa.String(30), nullable=False),
        sa.Column("investment_value", MONTANT),
        sa.Column("report_delay_days", sa.SmallInteger, nullable=False),
        sa.Column("approval_threshold", MONTANT),
        sa.Column("cleaning_fee_per_stay", MONTANT),
        sa.Column("tolerance_amount", MONTANT, nullable=False, server_default="1"),
        sa.Column("currency", sa.String(3), sa.ForeignKey("currency.code"), nullable=False, server_default="XOF"),
        sa.Column("change_reason", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("commission_rate >= 0 AND commission_rate <= 1", name="commission_rate"),
        sa.CheckConstraint("commission_base IN ('benefice_periode', 'brut', 'net_airbnb')", name="commission_base"),
        sa.CheckConstraint("report_delay_days BETWEEN 1 AND 365", name="report_delay_days"),
        sa.CheckConstraint("effective_to IS NULL OR effective_to > effective_from", name="dates"),
    )
    op.execute("ALTER TABLE contract_terms ADD CONSTRAINT ex_contract_terms_chevauchement EXCLUDE USING gist "
               "(contract_id WITH =, daterange(effective_from, coalesce(effective_to, 'infinity'::date)) WITH &&)")
    op.execute("""
        INSERT INTO management_contract (property_id, supplier_id, title, signed_on, notes)
        SELECT p.id, s.id, 'Contrat de gestion — appartement de Zogbo', DATE '2025-09-05',
               'Exemplaire fourni signé par les propriétaires ; signature de KEVIN GROUP non visible (doc 07, C8).'
        FROM property p, supplier s WHERE s.kind = 'conciergerie'
        ORDER BY p.id, s.id LIMIT 1
    """)
    op.execute("""
        INSERT INTO contract_terms (contract_id, effective_from, commission_rate, commission_base, investment_value,
                                    report_delay_days, tolerance_amount, change_reason)
        SELECT id, DATE '2025-09-05', 0.20, 'benefice_periode', 10607130, 45, 1,
               'Reprise du contrat signé le 05/09/2025 (articles 5, 6 et 8).'
        FROM management_contract
    """)

    op.create_table(
        "anomaly",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("property_id", sa.BigInteger, sa.ForeignKey("property.id"), nullable=False),
        sa.Column("rule_key", sa.String(40), nullable=False),
        sa.Column("fingerprint", sa.String(200), nullable=False, unique=True),
        sa.Column("severity", sa.String(15), nullable=False),
        sa.Column("status", sa.String(15), nullable=False, server_default="ouverte"),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("message", sa.Text, nullable=False),
        sa.Column("details", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("data_hash", sa.String(64), nullable=False),
        sa.Column("amount", MONTANT),
        sa.Column("period_month", sa.Date),
        sa.Column("reservation_id", sa.BigInteger, sa.ForeignKey("reservation.id")),
        sa.Column("expense_id", sa.BigInteger, sa.ForeignKey("expense.id")),
        sa.Column("statement_id", sa.BigInteger, sa.ForeignKey("concierge_statement.id")),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.Column("resolution_note", sa.Text),
        sa.CheckConstraint("severity IN ('info', 'a_verifier', 'important')", name="severity"),
        sa.CheckConstraint("status IN ('ouverte', 'en_discussion', 'justifiee', 'confirmee', 'close')", name="status"),
    )
    op.create_index("ix_anomaly_status", "anomaly", ["status", "severity"])


def downgrade() -> None:
    op.drop_table("anomaly")
    op.drop_table("contract_terms")
    op.drop_table("management_contract")

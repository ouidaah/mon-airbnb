"""Relevé des rechargements internet (Isocel) dans la messagerie, et journal des tâches planifiées (Sprint 6).

Revision ID: 0010
Revises: 0009
Create Date: 2026-10-23
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "internet_recharge",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("property_id", sa.BigInteger, sa.ForeignKey("property.id"), nullable=False),
        sa.Column("account_number", sa.String(30), nullable=False),
        sa.Column("recharged_at", sa.DateTime(timezone=True), nullable=False),  # date de l'e-mail de confirmation
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(3), sa.ForeignKey("currency.code"), nullable=False, server_default="XOF"),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_online_at", sa.DateTime(timezone=True)),  # reçu FedaPay rapproché
        sa.Column("message_id", sa.String(300), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("amount > 0", name="amount"),
    )
    op.create_index("ix_internet_recharge_recharged_at", "internet_recharge", ["recharged_at"])
    op.create_table(
        "task_run",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("task", sa.String(40), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("message", sa.Text),
        sa.Column("details", JSONB, nullable=False, server_default="{}"),
        sa.CheckConstraint("status IN ('ok', 'erreur')", name="status"),
    )
    op.create_index("ix_task_run_task_started", "task_run", ["task", "started_at"])


def downgrade() -> None:
    op.drop_table("task_run")
    op.drop_table("internet_recharge")

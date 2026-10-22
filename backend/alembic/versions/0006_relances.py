"""Relances automatiques du compte rendu de la conciergerie : journal des envois.

Revision ID: 0006
Revises: 0005
Create Date: 2026-10-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "email_reminder",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("kind", sa.String(30), nullable=False, server_default="compte_rendu"),
        sa.Column("period_start", sa.Date, nullable=False),  # début de la période attendue
        sa.Column("due_on", sa.Date, nullable=False),  # échéance contractuelle dépassée
        sa.Column("recipient", sa.String(200), nullable=False),
        sa.Column("copy_to", sa.String(200)),
        sa.Column("subject", sa.String(300), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("message", sa.Text),
        sa.CheckConstraint("status IN ('envoye', 'erreur')", name="status"),
    )
    op.create_index("ix_email_reminder_sent_at", "email_reminder", ["sent_at"])


def downgrade() -> None:
    op.drop_table("email_reminder")

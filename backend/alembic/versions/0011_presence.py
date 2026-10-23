"""Présence (Sprint 7) : captures du calendrier de la caméra et jours observés, par source (caméra, puis Nuki).

Un jour absent de presence_day n'est pas observé (« non couvert ») : ce n'est jamais une absence.

Revision ID: 0011
Revises: 0010
Create Date: 2026-10-23
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

TYPES_AVANT = "kind IN ('facture', 'recu', 'releve', 'contrat', 'rapport_conciergerie', 'import', 'autre')"
TYPES_APRES = ("kind IN ('facture', 'recu', 'releve', 'contrat', 'rapport_conciergerie', 'import', "
               "'capture_presence', 'autre')")


def upgrade() -> None:
    op.drop_constraint(op.f("ck_document_kind"), "document", type_="check")
    op.create_check_constraint("kind", "document", TYPES_APRES)
    op.create_table(
        "presence_capture",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("property_id", sa.BigInteger, sa.ForeignKey("property.id"), nullable=False),
        sa.Column("source", sa.String(10), nullable=False, server_default="camera"),
        sa.Column("month", sa.Date, nullable=False),  # premier jour du mois affiché sur la capture
        sa.Column("taken_on", sa.Date, nullable=False),  # jour où la capture a été faite
        sa.Column("document_id", sa.BigInteger, sa.ForeignKey("document.id"), nullable=False),
        sa.Column("covered_from", sa.Date),
        sa.Column("covered_to", sa.Date),
        sa.Column("validated_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("source IN ('camera', 'nuki')", name="source"),
        sa.CheckConstraint("covered_from IS NULL OR covered_to >= covered_from", name="couverture"),
    )
    op.create_table(
        "presence_day",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("property_id", sa.BigInteger, sa.ForeignKey("property.id"), nullable=False),
        sa.Column("source", sa.String(10), nullable=False),
        sa.Column("day", sa.Date, nullable=False),
        sa.Column("detected", sa.Boolean, nullable=False),
        sa.Column("capture_id", sa.BigInteger, sa.ForeignKey("presence_capture.id")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("source IN ('camera', 'nuki')", name="source"),
        sa.UniqueConstraint("property_id", "source", "day", name="uq_presence_day"),
    )


def downgrade() -> None:
    op.drop_table("presence_day")
    op.drop_table("presence_capture")
    op.execute("UPDATE document SET kind = 'autre' WHERE kind = 'capture_presence'")
    op.drop_constraint(op.f("ck_document_kind"), "document", type_="check")
    op.create_check_constraint("kind", "document", TYPES_AVANT)

"""Sprint 4 : imports de fichiers Airbnb et données Airbnb rattachées aux séjours.

- import_batch / import_row : import en deux temps (prévisualisation puis confirmation), fichier original conservé.
- reservation.airbnb_* : ce que dit Airbnb du séjour (dates, revenu hôte en devise d'origine, statut), conservé à côté
  de ce que déclare la conciergerie. Ces montants servent au rapprochement : ils ne s'ajoutent jamais au revenu.
- Le fichier original est conservé comme justificatif de type « import » (jamais servi tel quel).

Revision ID: 0007
Revises: 0006
Create Date: 2026-10-22
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "import_batch",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("property_id", sa.BigInteger, sa.ForeignKey("property.id"), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("adapter_key", sa.String(60), nullable=False),
        sa.Column("adapter_version", sa.String(10), nullable=False),
        sa.Column("document_id", sa.BigInteger, sa.ForeignKey("document.id")),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("status", sa.String(15), nullable=False),
        sa.Column("counts", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("coverage_start", sa.Date),
        sa.Column("coverage_end", sa.Date),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('previsualise', 'confirme', 'annule')", name="status"),
    )
    op.create_table(
        "import_row",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("import_id", sa.BigInteger, sa.ForeignKey("import_batch.id"), nullable=False),
        sa.Column("row_number", sa.Integer, nullable=False),
        sa.Column("normalized", postgresql.JSONB),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("messages", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("reservation_id", sa.BigInteger, sa.ForeignKey("reservation.id")),
        sa.Column("created_reservation", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.CheckConstraint("status IN ('nouvelle', 'rapprochee', 'dates_differentes', 'deja_importee', 'ignoree', "
                           "'rejetee')", name="status"),
        sa.UniqueConstraint("import_id", "row_number", name="uq_import_row_number"),
    )
    for colonne in (sa.Column("airbnb_check_in", sa.Date), sa.Column("airbnb_check_out", sa.Date),
                    sa.Column("airbnb_revenu", sa.Numeric(14, 2)), sa.Column("airbnb_devise", sa.String(3)),
                    sa.Column("airbnb_statut", sa.String(60)),
                    sa.Column("airbnb_import_id", sa.BigInteger, sa.ForeignKey("import_batch.id"))):
        op.add_column("reservation", colonne)


def downgrade() -> None:
    for colonne in ("airbnb_import_id", "airbnb_statut", "airbnb_devise", "airbnb_revenu", "airbnb_check_out",
                    "airbnb_check_in"):
        op.drop_column("reservation", colonne)
    op.drop_table("import_row")
    op.drop_table("import_batch")

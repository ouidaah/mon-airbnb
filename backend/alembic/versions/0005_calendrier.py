"""Sprint 3 : blocages de calendrier, événements du calendrier Airbnb (iCal), synchronisations.

- calendar_block : blocages saisis par le propriétaire (usage propriétaire, travaux, non commercialisé, autre).
  Non-chevauchement garanti par la base. Seuls ces blocages qualifiés réduisent les nuits réservables (D13).
- airbnb_calendar_event : nuits réservées / bloquées lues dans l'export iCal d'Airbnb. Minimisation : ni nom,
  ni téléphone ; seul le code de réservation est conservé. Un événement disparu du flux n'est pas effacé.
- calendar_sync : historique des synchronisations.
- property.ical_url_chiffre : lien d'export chiffré (Fernet, clé dérivée de SECRET_KEY), jamais renvoyé par l'API.

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "calendar_block",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("property_id", sa.BigInteger, sa.ForeignKey("property.id"), nullable=False),
        sa.Column("start_date", sa.Date, nullable=False),
        sa.Column("end_date", sa.Date, nullable=False),  # exclue : nuits du start_date à la veille de end_date
        sa.Column("reason", sa.String(30), nullable=False),
        sa.Column("note", sa.Text),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("end_date > start_date", name="dates"),
        sa.CheckConstraint("reason IN ('usage_proprietaire', 'travaux', 'non_commercialise', 'autre')", name="reason"),
    )
    op.execute("ALTER TABLE calendar_block ADD CONSTRAINT ex_calendar_block_chevauchement "
               "EXCLUDE USING gist (property_id WITH =, daterange(start_date, end_date) WITH &&)")

    op.create_table(
        "calendar_sync",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("property_id", sa.BigInteger, sa.ForeignKey("property.id"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("message", sa.Text),
        sa.Column("events_total", sa.Integer),
        sa.Column("added", sa.Integer),
        sa.Column("updated", sa.Integer),
        sa.Column("removed", sa.Integer),
        sa.Column("origin", sa.String(20), nullable=False, server_default="manuel"),
        sa.CheckConstraint("status IN ('ok', 'erreur')", name="status"),
    )

    op.create_table(
        "airbnb_calendar_event",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("property_id", sa.BigInteger, sa.ForeignKey("property.id"), nullable=False),
        sa.Column("uid", sa.String(255), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("start_date", sa.Date, nullable=False),
        sa.Column("end_date", sa.Date, nullable=False),
        sa.Column("confirmation_code", sa.String(20)),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("removed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("end_date > start_date", name="dates"),
        sa.CheckConstraint("kind IN ('reserve', 'bloque')", name="kind"),
        sa.UniqueConstraint("property_id", "uid", name="uq_airbnb_calendar_event_uid"),
    )
    op.create_index("ix_airbnb_calendar_event_dates", "airbnb_calendar_event", ["property_id", "start_date"])

    op.add_column("property", sa.Column("ical_url_chiffre", sa.Text))


def downgrade() -> None:
    op.drop_column("property", "ical_url_chiffre")
    op.drop_table("airbnb_calendar_event")
    op.drop_table("calendar_sync")
    op.drop_table("calendar_block")

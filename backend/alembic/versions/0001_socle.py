"""Socle : devises, logement, utilisateur, journal en ajout seul.

Revision ID: 0001
Revises:
Create Date: 2026-10-22
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Nécessaire aux contraintes de non-chevauchement (réservations, blocages, contrats) des sprints suivants
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    currency = op.create_table(
        "currency",
        sa.Column("code", sa.String(3), primary_key=True),
        sa.Column("label", sa.String(50), nullable=False),
        sa.Column("minor_units", sa.SmallInteger, nullable=False),
        sa.CheckConstraint("minor_units BETWEEN 0 AND 4", name="minor_units"),
    )
    op.bulk_insert(currency, [
        {"code": "XOF", "label": "Franc CFA BCEAO", "minor_units": 0},
        {"code": "EUR", "label": "Euro", "minor_units": 2},
        {"code": "USD", "label": "Dollar américain", "minor_units": 2},
    ])

    op.create_table(
        "property",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("address", sa.Text),
        sa.Column("city", sa.String(120)),
        sa.Column("country", sa.String(2), nullable=False, server_default="BJ"),
        sa.Column("timezone", sa.String(50), nullable=False, server_default="Africa/Porto-Novo"),
        sa.Column("default_currency", sa.String(3), sa.ForeignKey("currency.code", name="fk_property_default_currency_currency"),
                  nullable=False, server_default="XOF"),
        sa.Column("commercial_start", sa.Date),
        sa.Column("commercial_end", sa.Date),
        sa.Column("airbnb_listing_id", sa.String(50)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("commercial_end IS NULL OR commercial_end > commercial_start",
                           name="commercial_period"),
    )

    op.create_table(
        "app_user",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("password_hash", sa.Text, nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("failed_count", sa.SmallInteger, nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True)),
        sa.Column("last_login_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("username", name="uq_app_user_username"),
    )

    op.create_table(
        "audit_log",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("user_id", sa.BigInteger, sa.ForeignKey("app_user.id", name="fk_audit_log_user_id_app_user")),
        sa.Column("ip", postgresql.INET),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("entity_type", sa.String(64)),
        sa.Column("entity_id", sa.BigInteger),
        sa.Column("before", postgresql.JSONB),
        sa.Column("after", postgresql.JSONB),
    )
    op.create_index("ix_audit_log_at", "audit_log", ["at"])
    op.create_index("ix_audit_log_entity", "audit_log", ["entity_type", "entity_id"])

    # Journal en ajout seul : toute modification ou suppression est refusée par la base elle-même
    op.execute("""
        CREATE FUNCTION audit_log_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'audit_log est en ajout seul (% refusé)', TG_OP;
        END;
        $$;
    """)
    op.execute("""
        CREATE TRIGGER audit_log_append_only
        BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_log
        FOR EACH STATEMENT EXECUTE FUNCTION audit_log_append_only();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS audit_log_append_only ON audit_log")
    op.execute("DROP FUNCTION IF EXISTS audit_log_append_only()")
    op.drop_table("audit_log")
    op.drop_table("app_user")
    op.drop_table("property")
    op.drop_table("currency")

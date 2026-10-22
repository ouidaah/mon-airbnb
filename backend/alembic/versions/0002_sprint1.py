"""Sprint 1 : sessions, référentiels, réservations, mouvements, versements, dépenses, justificatifs,
comptes rendus de la conciergerie.

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-22
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

MONTANT = sa.Numeric(14, 2)


def _id():
    return sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True)


def _horodatages():
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    ]


def _fk(colonne, table, nullable=True, **kw):
    return sa.Column(colonne, sa.BigInteger, sa.ForeignKey(f"{table}.id"), nullable=nullable, **kw)


def upgrade() -> None:
    # --- Sécurité ---
    op.create_table(
        "user_session",
        _id(),
        _fk("user_id", "app_user", nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("csrf_token", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("ip", postgresql.INET),
        sa.Column("user_agent", sa.String(300)),
    )
    op.create_table(
        "login_attempt",
        _id(),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("ip", postgresql.INET),
        sa.Column("succeeded", sa.Boolean, nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_login_attempt_username_at", "login_attempt", ["username", "at"])
    op.create_index("ix_login_attempt_ip_at", "login_attempt", ["ip", "at"])

    # --- Référentiels ---
    categorie = op.create_table(
        "expense_category",
        _id(),
        _fk("parent_id", "expense_category"),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("nature", sa.String(20), nullable=False, server_default="exploitation"),
        sa.Column("system_key", sa.String(40), unique=True),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.SmallInteger, nullable=False, server_default="0"),
        sa.CheckConstraint("nature IN ('exploitation', 'investissement', 'hors_resultat')", name="nature"),
    )
    op.execute("ALTER TABLE expense_category ADD CONSTRAINT uq_expense_category_parent_name "
               "UNIQUE NULLS NOT DISTINCT (parent_id, name)")
    op.bulk_insert(categorie, [
        {"name": nom, "nature": nature, "system_key": cle, "sort_order": i}
        for i, (cle, nom, nature) in enumerate([
            ("commission_conciergerie", "Commission de conciergerie", "exploitation"),
            ("menage", "Ménage", "exploitation"),
            ("linge", "Linge et blanchisserie", "exploitation"),
            ("consommables", "Consommables", "exploitation"),
            ("eau", "Eau", "exploitation"),
            ("electricite", "Électricité", "exploitation"),
            ("internet", "Internet", "exploitation"),
            ("maintenance", "Maintenance et réparations", "exploitation"),
            ("equipements", "Équipements et mobilier", "investissement"),
            ("travaux", "Travaux", "investissement"),
            ("frais_airbnb", "Frais Airbnb", "exploitation"),
            ("taxes_assurances", "Taxes et assurances", "exploitation"),
            ("frais_bancaires", "Frais bancaires", "exploitation"),
            ("divers", "Divers", "exploitation"),
        ], start=1)
    ])

    fournisseur = op.create_table(
        "supplier",
        _id(),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("normalized_name", sa.String(120), nullable=False, unique=True),
        sa.Column("kind", sa.String(20), nullable=False, server_default="autre"),
        sa.Column("contact", sa.Text),
        sa.Column("notes", sa.Text),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("kind IN ('conciergerie', 'artisan', 'fournisseur', 'administration', 'autre')", name="kind"),
    )
    op.bulk_insert(fournisseur, [{"name": "KEVIN GROUP", "normalized_name": "kevin group", "kind": "conciergerie"}])

    op.execute("INSERT INTO property (name, city, commercial_start) "
               "SELECT 'Appartement Zogbo', 'Cotonou', DATE '2025-10-06' WHERE NOT EXISTS (SELECT 1 FROM property)")

    op.create_table(
        "document",
        _id(),
        sa.Column("sha256", sa.String(64), nullable=False, unique=True),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("storage_key", sa.String(120), nullable=False, unique=True),
        sa.Column("mime_type", sa.String(60), nullable=False),
        sa.Column("size_bytes", sa.Integer, nullable=False),
        sa.Column("kind", sa.String(30), nullable=False, server_default="facture"),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("kind IN ('facture', 'recu', 'releve', 'contrat', 'rapport_conciergerie', 'import', 'autre')",
                           name="kind"),
        sa.CheckConstraint("size_bytes > 0", name="size_bytes"),
    )

    # --- Comptes rendus de la conciergerie ---
    op.create_table(
        "concierge_statement",
        _id(),
        _fk("property_id", "property", nullable=False),
        _fk("supplier_id", "supplier", nullable=False),
        sa.Column("number", sa.Integer, nullable=False),
        sa.Column("period_start", sa.Date, nullable=False),
        sa.Column("period_end", sa.Date, nullable=False),
        sa.Column("received_on", sa.Date),
        _fk("document_id", "document"),
        sa.Column("currency", sa.String(3), sa.ForeignKey("currency.code"), nullable=False, server_default="XOF"),
        sa.Column("commission_rate", sa.Numeric(6, 4), nullable=False),
        sa.Column("declared_revenue", MONTANT),
        sa.Column("declared_expenses", MONTANT),
        sa.Column("declared_profit", MONTANT),
        sa.Column("declared_commission", MONTANT),
        sa.Column("declared_owner_amount", MONTANT),
        sa.Column("declared_cumulative_revenue", MONTANT),
        sa.Column("declared_cumulative_profit", MONTANT),
        sa.Column("declared_remaining", MONTANT),
        sa.Column("status", sa.String(20), nullable=False, server_default="saisi"),
        sa.Column("notes", sa.Text),
        *_horodatages(),
        sa.UniqueConstraint("property_id", "number", name="uq_concierge_statement_number"),
        sa.CheckConstraint("period_end > period_start", name="period"),
        sa.CheckConstraint("commission_rate >= 0 AND commission_rate <= 1", name="commission_rate"),
        sa.CheckConstraint("status IN ('saisi', 'rapproche', 'conteste', 'clos')", name="status"),
    )

    # --- Réservations, versements, mouvements ---
    op.create_table(
        "reservation",
        _id(),
        _fk("property_id", "property", nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("confirmation_code", sa.String(40)),
        sa.Column("booked_on", sa.Date),
        sa.Column("check_in", sa.Date, nullable=False),
        sa.Column("check_out", sa.Date, nullable=False),
        sa.Column("nights", sa.Integer, sa.Computed("check_out - check_in", persisted=True)),
        sa.Column("status", sa.String(20), nullable=False, server_default="confirmee"),
        sa.Column("cancelled_on", sa.Date),
        sa.Column("cancel_reason", sa.Text),
        sa.Column("guest_label", sa.String(60)),
        sa.Column("guests_count", sa.SmallInteger),
        sa.Column("currency", sa.String(3), sa.ForeignKey("currency.code"), nullable=False, server_default="XOF"),
        _fk("statement_id", "concierge_statement"),
        sa.Column("notes", sa.Text),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        *_horodatages(),
        sa.CheckConstraint("check_out > check_in", name="dates"),
        sa.CheckConstraint("source IN ('airbnb', 'agence', 'direct', 'autre')", name="source"),
        sa.CheckConstraint("status IN ('confirmee', 'annulee')", name="status"),
        sa.CheckConstraint("status <> 'annulee' OR cancel_reason IS NOT NULL", name="cancel_reason"),
        sa.UniqueConstraint("source", "confirmation_code", name="uq_reservation_source_code"),
    )
    op.execute("ALTER TABLE reservation ADD CONSTRAINT ex_reservation_chevauchement "
               "EXCLUDE USING gist (property_id WITH =, daterange(check_in, check_out) WITH &&) "
               "WHERE (status <> 'annulee')")
    op.create_index("ix_reservation_check_in", "reservation", ["property_id", "check_in"])

    op.create_table(
        "payout",
        _id(),
        _fk("property_id", "property", nullable=False),
        sa.Column("payer", sa.String(20), nullable=False),
        sa.Column("reference", sa.String(80)),
        sa.Column("payout_date", sa.Date, nullable=False),
        sa.Column("amount", MONTANT, nullable=False),
        sa.Column("currency", sa.String(3), sa.ForeignKey("currency.code"), nullable=False),
        sa.Column("payment_method", sa.String(30)),
        sa.Column("destination_label", sa.String(120)),
        sa.Column("bank_received_on", sa.Date),
        sa.Column("bank_amount", MONTANT),
        sa.Column("bank_currency", sa.String(3), sa.ForeignKey("currency.code")),
        _fk("document_id", "document"),
        sa.Column("notes", sa.Text),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("amount > 0", name="amount"),
        sa.CheckConstraint("payer IN ('airbnb', 'conciergerie', 'voyageur', 'autre')", name="payer"),
    )
    op.execute("CREATE UNIQUE INDEX uq_payout_payer_reference ON payout (payer, reference) WHERE reference IS NOT NULL")

    op.create_table(
        "money_movement",
        _id(),
        _fk("property_id", "property", nullable=False),
        _fk("reservation_id", "reservation"),
        _fk("payout_id", "payout"),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("amount", MONTANT, nullable=False),
        sa.Column("currency", sa.String(3), sa.ForeignKey("currency.code"), nullable=False),
        sa.Column("movement_date", sa.Date, nullable=False),
        sa.Column("source", sa.String(30), nullable=False),
        sa.Column("external_ref", sa.String(80)),
        sa.Column("natural_key", sa.String(200), unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "kind IN ('montant_declare', 'hebergement', 'menage_voyageur', 'frais_service_hote', 'taxe_retenue', "
            "'taxe_sejour_collectee', 'ajustement', 'remboursement', 'indemnite_annulation', 'resolution', "
            "'autre_retenue')", name="kind"),
        sa.CheckConstraint("source IN ('compte_rendu', 'manuel', 'airbnb_csv')", name="source"),
    )
    op.create_index("ix_money_movement_reservation_id", "money_movement", ["reservation_id"])
    op.create_index("ix_money_movement_movement_date", "money_movement", ["movement_date"])

    # --- Dépenses ---
    op.create_table(
        "expense",
        _id(),
        _fk("property_id", "property", nullable=False),
        _fk("category_id", "expense_category", nullable=False),
        _fk("supplier_id", "supplier"),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("expense_date", sa.Date, nullable=False),
        sa.Column("payment_date", sa.Date),
        sa.Column("service_period_start", sa.Date),
        sa.Column("service_period_end", sa.Date),
        sa.Column("invoice_number", sa.String(60)),
        sa.Column("amount_excl_tax", MONTANT),
        sa.Column("tax_amount", MONTANT),
        sa.Column("amount_total", MONTANT, nullable=False),
        sa.Column("currency", sa.String(3), sa.ForeignKey("currency.code"), nullable=False),
        sa.Column("is_credit_note", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("payment_method", sa.String(30)),
        sa.Column("status", sa.String(20), nullable=False, server_default="a_verifier"),
        _fk("reservation_id", "reservation"),
        _fk("payout_id", "payout"),
        _fk("statement_id", "concierge_statement"),
        sa.Column("owner_approved", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("cancel_reason", sa.Text),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)),
        sa.Column("comments", sa.Text),
        sa.Column("origin", sa.String(20), nullable=False, server_default="manuel"),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        *_horodatages(),
        sa.CheckConstraint("amount_total > 0", name="amount_total"),
        sa.CheckConstraint("amount_excl_tax IS NULL OR tax_amount IS NULL OR amount_excl_tax + tax_amount = amount_total",
                           name="ht_tva_ttc"),
        sa.CheckConstraint("status IN ('a_payer', 'paye', 'a_verifier', 'annule')", name="status"),
        sa.CheckConstraint("status <> 'paye' OR payment_date IS NOT NULL", name="paye_date"),
        sa.CheckConstraint("status <> 'annule' OR cancel_reason IS NOT NULL", name="annule_motif"),
        sa.CheckConstraint("service_period_end IS NULL OR service_period_start IS NULL "
                           "OR service_period_end >= service_period_start", name="periode"),
        sa.CheckConstraint(
            "payment_method IS NULL OR payment_method IN ('especes', 'virement', 'mobile_money', 'carte', 'cheque', "
            "'paye_par_conciergerie', 'retenu_sur_reversement', 'autre')", name="payment_method"),
        sa.CheckConstraint("origin IN ('manuel', 'compte_rendu', 'ocr', 'import')", name="origin"),
    )
    op.create_index("ix_expense_property_date", "expense", ["property_id", "expense_date"])
    op.create_index("ix_expense_status", "expense", ["status"])
    op.create_index("ix_expense_supplier_invoice", "expense", ["supplier_id", "invoice_number"])
    op.create_index("ix_expense_category_id", "expense", ["category_id"])
    op.create_index("ix_expense_statement_id", "expense", ["statement_id"])

    op.create_table(
        "expense_document",
        sa.Column("expense_id", sa.BigInteger, sa.ForeignKey("expense.id"), primary_key=True),
        sa.Column("document_id", sa.BigInteger, sa.ForeignKey("document.id"), primary_key=True),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "concierge_statement_line",
        _id(),
        _fk("statement_id", "concierge_statement", nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("position", sa.SmallInteger, nullable=False),
        sa.Column("label_as_written", sa.String(200), nullable=False),
        sa.Column("amount_as_written", MONTANT),
        _fk("reservation_id", "reservation"),
        _fk("expense_id", "expense"),
        sa.Column("note", sa.Text),
        sa.CheckConstraint("kind IN ('sejour', 'charge')", name="kind"),
        sa.UniqueConstraint("statement_id", "kind", "position", name="uq_statement_line_position"),
    )


def downgrade() -> None:
    for table in ("concierge_statement_line", "expense_document", "expense", "money_movement", "payout",
                  "reservation", "concierge_statement", "document", "supplier", "expense_category",
                  "login_attempt", "user_session"):
        op.drop_table(table)
    # Le logement créé par cette migration est conservé (il peut avoir été saisi avant)

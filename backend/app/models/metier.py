"""Tables métier du Sprint 1. Les contraintes d'intégrité sont posées par la migration 0002 (source de vérité)."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

Montant = Numeric(14, 2)


def _id():
    return mapped_column(BigInteger, Identity(always=True), primary_key=True)


class UserSession(Base):
    __tablename__ = "user_session"

    id: Mapped[int] = _id()
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(String(300))


class LoginAttempt(Base):
    __tablename__ = "login_attempt"

    id: Mapped[int] = _id()
    username: Mapped[str] = mapped_column(String(64))
    ip: Mapped[str | None] = mapped_column(INET)
    succeeded: Mapped[bool]
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ExpenseCategory(Base):
    __tablename__ = "expense_category"

    id: Mapped[int] = _id()
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("expense_category.id"))
    name: Mapped[str] = mapped_column(String(80))
    nature: Mapped[str] = mapped_column(String(20), server_default="exploitation")
    system_key: Mapped[str | None] = mapped_column(String(40), unique=True)
    is_active: Mapped[bool] = mapped_column(server_default="true")
    sort_order: Mapped[int] = mapped_column(SmallInteger, server_default="0")


class Supplier(Base):
    __tablename__ = "supplier"

    id: Mapped[int] = _id()
    name: Mapped[str] = mapped_column(String(120))
    normalized_name: Mapped[str] = mapped_column(String(120), unique=True)
    kind: Mapped[str] = mapped_column(String(20), server_default="autre")
    contact: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Document(Base):
    __tablename__ = "document"

    id: Mapped[int] = _id()
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(120), unique=True)
    mime_type: Mapped[str] = mapped_column(String(60))
    size_bytes: Mapped[int]
    kind: Mapped[str] = mapped_column(String(30), server_default="facture")
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ConciergeStatement(Base):
    __tablename__ = "concierge_statement"

    id: Mapped[int] = _id()
    property_id: Mapped[int] = mapped_column(ForeignKey("property.id"))
    supplier_id: Mapped[int] = mapped_column(ForeignKey("supplier.id"))
    number: Mapped[int]
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    received_on: Mapped[date | None] = mapped_column(Date)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("document.id"))
    currency: Mapped[str] = mapped_column(ForeignKey("currency.code"), server_default="XOF")
    commission_rate: Mapped[Decimal] = mapped_column(Numeric(6, 4))
    declared_revenue: Mapped[Decimal | None] = mapped_column(Montant)
    declared_expenses: Mapped[Decimal | None] = mapped_column(Montant)
    declared_profit: Mapped[Decimal | None] = mapped_column(Montant)
    declared_commission: Mapped[Decimal | None] = mapped_column(Montant)
    declared_owner_amount: Mapped[Decimal | None] = mapped_column(Montant)
    declared_cumulative_revenue: Mapped[Decimal | None] = mapped_column(Montant)
    declared_cumulative_profit: Mapped[Decimal | None] = mapped_column(Montant)
    declared_remaining: Mapped[Decimal | None] = mapped_column(Montant)
    status: Mapped[str] = mapped_column(String(20), server_default="saisi")
    notes: Mapped[str | None] = mapped_column(Text)
    # Dépense « commission » générée pour ce compte rendu (D9) ; use_alter : clés croisées avec expense
    commission_expense_id: Mapped[int | None] = mapped_column(ForeignKey("expense.id", use_alter=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    lines: Mapped[list["ConciergeStatementLine"]] = relationship(
        order_by="(ConciergeStatementLine.kind.desc(), ConciergeStatementLine.position)", lazy="selectin")


class ConciergeStatementLine(Base):
    __tablename__ = "concierge_statement_line"

    id: Mapped[int] = _id()
    statement_id: Mapped[int] = mapped_column(ForeignKey("concierge_statement.id"))
    kind: Mapped[str] = mapped_column(String(10))
    position: Mapped[int] = mapped_column(SmallInteger)
    label_as_written: Mapped[str] = mapped_column(String(200))
    amount_as_written: Mapped[Decimal | None] = mapped_column(Montant)
    reservation_id: Mapped[int | None] = mapped_column(ForeignKey("reservation.id"))
    expense_id: Mapped[int | None] = mapped_column(ForeignKey("expense.id"))
    note: Mapped[str | None] = mapped_column(Text)


class Reservation(Base):
    __tablename__ = "reservation"

    id: Mapped[int] = _id()
    property_id: Mapped[int] = mapped_column(ForeignKey("property.id"))
    source: Mapped[str] = mapped_column(String(20))
    confirmation_code: Mapped[str | None] = mapped_column(String(40))
    booked_on: Mapped[date | None] = mapped_column(Date)
    check_in: Mapped[date] = mapped_column(Date)
    check_out: Mapped[date] = mapped_column(Date)
    nights: Mapped[int] = mapped_column(Computed("check_out - check_in", persisted=True))
    status: Mapped[str] = mapped_column(String(20), server_default="confirmee")
    cancelled_on: Mapped[date | None] = mapped_column(Date)
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    guest_label: Mapped[str | None] = mapped_column(String(60))
    guests_count: Mapped[int | None] = mapped_column(SmallInteger)
    currency: Mapped[str] = mapped_column(ForeignKey("currency.code"), server_default="XOF")
    statement_id: Mapped[int | None] = mapped_column(ForeignKey("concierge_statement.id"))
    notes: Mapped[str | None] = mapped_column(Text)
    # Ce que dit Airbnb du séjour (import d'un export Airbnb) : sert au rapprochement, jamais au revenu
    airbnb_check_in: Mapped[date | None] = mapped_column(Date)
    airbnb_check_out: Mapped[date | None] = mapped_column(Date)
    airbnb_revenu: Mapped[Decimal | None] = mapped_column(Montant)
    airbnb_devise: Mapped[str | None] = mapped_column(String(3))
    airbnb_statut: Mapped[str | None] = mapped_column(String(60))
    airbnb_import_id: Mapped[int | None] = mapped_column(ForeignKey("import_batch.id"))
    version: Mapped[int] = mapped_column(server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    movements: Mapped[list["MoneyMovement"]] = relationship(order_by="MoneyMovement.id", lazy="selectin")


class Payout(Base):
    __tablename__ = "payout"

    id: Mapped[int] = _id()
    property_id: Mapped[int] = mapped_column(ForeignKey("property.id"))
    payer: Mapped[str] = mapped_column(String(20))
    reference: Mapped[str | None] = mapped_column(String(80))
    payout_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Montant)
    currency: Mapped[str] = mapped_column(ForeignKey("currency.code"))
    payment_method: Mapped[str | None] = mapped_column(String(30))
    destination_label: Mapped[str | None] = mapped_column(String(120))
    bank_received_on: Mapped[date | None] = mapped_column(Date)
    bank_amount: Mapped[Decimal | None] = mapped_column(Montant)
    bank_currency: Mapped[str | None] = mapped_column(ForeignKey("currency.code"))
    document_id: Mapped[int | None] = mapped_column(ForeignKey("document.id"))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MoneyMovement(Base):
    __tablename__ = "money_movement"

    id: Mapped[int] = _id()
    property_id: Mapped[int] = mapped_column(ForeignKey("property.id"))
    reservation_id: Mapped[int | None] = mapped_column(ForeignKey("reservation.id"))
    payout_id: Mapped[int | None] = mapped_column(ForeignKey("payout.id"))
    kind: Mapped[str] = mapped_column(String(30))
    amount: Mapped[Decimal] = mapped_column(Montant)
    currency: Mapped[str] = mapped_column(ForeignKey("currency.code"))
    movement_date: Mapped[date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(30))
    external_ref: Mapped[str | None] = mapped_column(String(80))
    natural_key: Mapped[str | None] = mapped_column(String(200), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Expense(Base):
    __tablename__ = "expense"

    id: Mapped[int] = _id()
    property_id: Mapped[int] = mapped_column(ForeignKey("property.id"))
    category_id: Mapped[int] = mapped_column(ForeignKey("expense_category.id"))
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("supplier.id"))
    label: Mapped[str] = mapped_column(String(200))
    expense_date: Mapped[date] = mapped_column(Date)
    payment_date: Mapped[date | None] = mapped_column(Date)
    service_period_start: Mapped[date | None] = mapped_column(Date)
    service_period_end: Mapped[date | None] = mapped_column(Date)
    invoice_number: Mapped[str | None] = mapped_column(String(60))
    amount_excl_tax: Mapped[Decimal | None] = mapped_column(Montant)
    tax_amount: Mapped[Decimal | None] = mapped_column(Montant)
    amount_total: Mapped[Decimal] = mapped_column(Montant)
    currency: Mapped[str] = mapped_column(ForeignKey("currency.code"))
    is_credit_note: Mapped[bool] = mapped_column(server_default="false")
    payment_method: Mapped[str | None] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20), server_default="a_verifier")
    reservation_id: Mapped[int | None] = mapped_column(ForeignKey("reservation.id"))
    payout_id: Mapped[int | None] = mapped_column(ForeignKey("payout.id"))
    statement_id: Mapped[int | None] = mapped_column(ForeignKey("concierge_statement.id"))
    owner_approved: Mapped[bool] = mapped_column(server_default="false")
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    comments: Mapped[str | None] = mapped_column(Text)
    origin: Mapped[str] = mapped_column(String(20), server_default="manuel")
    version: Mapped[int] = mapped_column(server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    documents: Mapped[list[Document]] = relationship(secondary="expense_document", lazy="selectin",
                                                     order_by="Document.id")


class ExpenseDocument(Base):
    __tablename__ = "expense_document"

    expense_id: Mapped[int] = mapped_column(ForeignKey("expense.id"), primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("document.id"), primary_key=True)
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CalendarBlock(Base):
    """Blocage saisi par le propriétaire ; seuls ces blocages réduisent les nuits réservables (D13)."""

    __tablename__ = "calendar_block"

    id: Mapped[int] = _id()
    property_id: Mapped[int] = mapped_column(ForeignKey("property.id"))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)  # exclue
    reason: Mapped[str] = mapped_column(String(30))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CalendarSync(Base):
    __tablename__ = "calendar_sync"

    id: Mapped[int] = _id()
    property_id: Mapped[int] = mapped_column(ForeignKey("property.id"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    status: Mapped[str] = mapped_column(String(10))
    message: Mapped[str | None] = mapped_column(Text)
    events_total: Mapped[int | None]
    added: Mapped[int | None]
    updated: Mapped[int | None]
    removed: Mapped[int | None]
    origin: Mapped[str] = mapped_column(String(20), server_default="manuel")


class AirbnbCalendarEvent(Base):
    """Nuits réservées ou bloquées lues dans l'export iCal d'Airbnb (sans nom ni téléphone)."""

    __tablename__ = "airbnb_calendar_event"

    id: Mapped[int] = _id()
    property_id: Mapped[int] = mapped_column(ForeignKey("property.id"))
    uid: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(10))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    confirmation_code: Mapped[str | None] = mapped_column(String(20))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EmailReminder(Base):
    """Journal des relances envoyées (ou tentées) à la conciergerie."""

    __tablename__ = "email_reminder"

    id: Mapped[int] = _id()
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    kind: Mapped[str] = mapped_column(String(30), server_default="compte_rendu")
    period_start: Mapped[date] = mapped_column(Date)
    due_on: Mapped[date] = mapped_column(Date)
    recipient: Mapped[str] = mapped_column(String(200))
    copy_to: Mapped[str | None] = mapped_column(String(200))
    subject: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(10))
    message: Mapped[str | None] = mapped_column(Text)


class ImportBatch(Base):
    __tablename__ = "import_batch"

    id: Mapped[int] = _id()
    property_id: Mapped[int] = mapped_column(ForeignKey("property.id"))
    kind: Mapped[str] = mapped_column(String(40))
    adapter_key: Mapped[str] = mapped_column(String(60))
    adapter_version: Mapped[str] = mapped_column(String(10))
    document_id: Mapped[int | None] = mapped_column(ForeignKey("document.id"))
    original_filename: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(15))
    counts: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    coverage_start: Mapped[date | None] = mapped_column(Date)
    coverage_end: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    rows: Mapped[list["ImportRow"]] = relationship(order_by="ImportRow.row_number", lazy="selectin")


class ImportRow(Base):
    __tablename__ = "import_row"

    id: Mapped[int] = _id()
    import_id: Mapped[int] = mapped_column(ForeignKey("import_batch.id"))
    row_number: Mapped[int]
    normalized: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20))
    messages: Mapped[list] = mapped_column(JSONB, server_default="[]")
    reservation_id: Mapped[int | None] = mapped_column(ForeignKey("reservation.id"))
    created_reservation: Mapped[bool] = mapped_column(server_default="false")


class ManagementContract(Base):
    __tablename__ = "management_contract"

    id: Mapped[int] = _id()
    property_id: Mapped[int] = mapped_column(ForeignKey("property.id"))
    supplier_id: Mapped[int] = mapped_column(ForeignKey("supplier.id"))
    title: Mapped[str] = mapped_column(String(200))
    signed_on: Mapped[date | None] = mapped_column(Date)
    ended_on: Mapped[date | None] = mapped_column(Date)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("document.id"))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ContractTerms(Base):
    """Conditions du contrat en vigueur à partir d'une date ; jamais modifiées : une nouvelle version les remplace."""

    __tablename__ = "contract_terms"

    id: Mapped[int] = _id()
    contract_id: Mapped[int] = mapped_column(ForeignKey("management_contract.id"))
    effective_from: Mapped[date] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date)
    commission_rate: Mapped[Decimal] = mapped_column(Numeric(6, 4))
    commission_base: Mapped[str] = mapped_column(String(30))
    investment_value: Mapped[Decimal | None] = mapped_column(Montant)
    report_delay_days: Mapped[int] = mapped_column(SmallInteger)
    approval_threshold: Mapped[Decimal | None] = mapped_column(Montant)
    cleaning_fee_per_stay: Mapped[Decimal | None] = mapped_column(Montant)
    tolerance_amount: Mapped[Decimal] = mapped_column(Montant, server_default="1")
    rent_deducted: Mapped[bool] = mapped_column(server_default="false")  # loyer déduit du bénéfice (base commission)
    rent_counted_from: Mapped[date | None] = mapped_column(Date)  # loyer antérieur : dans l'investissement
    currency: Mapped[str] = mapped_column(ForeignKey("currency.code"), server_default="XOF")
    change_reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Anomaly(Base):
    __tablename__ = "anomaly"

    id: Mapped[int] = _id()
    property_id: Mapped[int] = mapped_column(ForeignKey("property.id"))
    rule_key: Mapped[str] = mapped_column(String(40))
    fingerprint: Mapped[str] = mapped_column(String(200), unique=True)
    severity: Mapped[str] = mapped_column(String(15))
    status: Mapped[str] = mapped_column(String(15), server_default="ouverte")
    title: Mapped[str] = mapped_column(String(300))
    message: Mapped[str] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    data_hash: Mapped[str] = mapped_column(String(64))
    amount: Mapped[Decimal | None] = mapped_column(Montant)
    period_month: Mapped[date | None] = mapped_column(Date)
    reservation_id: Mapped[int | None] = mapped_column(ForeignKey("reservation.id"))
    expense_id: Mapped[int | None] = mapped_column(ForeignKey("expense.id"))
    statement_id: Mapped[int | None] = mapped_column(ForeignKey("concierge_statement.id"))
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_note: Mapped[str | None] = mapped_column(Text)


class InternetRecharge(Base):
    """Rechargement Isocel constaté dans la messagerie du propriétaire (preuve du rechargement, pas du payeur)."""

    __tablename__ = "internet_recharge"

    id: Mapped[int] = _id()
    property_id: Mapped[int] = mapped_column(ForeignKey("property.id"))
    account_number: Mapped[str] = mapped_column(String(30))
    recharged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    amount: Mapped[Decimal] = mapped_column(Montant)
    currency: Mapped[str] = mapped_column(ForeignKey("currency.code"), server_default="XOF")
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    paid_online_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    message_id: Mapped[str] = mapped_column(String(300), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TaskRun(Base):
    """Journal des tâches planifiées (page Santé, notifications d'échec)."""

    __tablename__ = "task_run"

    id: Mapped[int] = _id()
    task: Mapped[str] = mapped_column(String(40))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(10))
    message: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(JSONB, server_default="{}")


class PresenceCapture(Base):
    """Capture du calendrier de la caméra (Tapo) : un mois, une période couverte, validée par le propriétaire."""

    __tablename__ = "presence_capture"

    id: Mapped[int] = _id()
    property_id: Mapped[int] = mapped_column(ForeignKey("property.id"))
    source: Mapped[str] = mapped_column(String(10), server_default="camera")
    month: Mapped[date] = mapped_column(Date)
    taken_on: Mapped[date] = mapped_column(Date)
    document_id: Mapped[int] = mapped_column(ForeignKey("document.id"))
    covered_from: Mapped[date | None] = mapped_column(Date)
    covered_to: Mapped[date | None] = mapped_column(Date)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PresenceDay(Base):
    """Jour observé par une source ; un jour sans ligne n'est pas observé (jamais une absence)."""

    __tablename__ = "presence_day"

    id: Mapped[int] = _id()
    property_id: Mapped[int] = mapped_column(ForeignKey("property.id"))
    source: Mapped[str] = mapped_column(String(10))
    day: Mapped[date] = mapped_column(Date)
    detected: Mapped[bool]
    capture_id: Mapped[int | None] = mapped_column(ForeignKey("presence_capture.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

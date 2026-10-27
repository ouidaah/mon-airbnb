"""Tables du socle (Sprint 0) : devises, logement, utilisateur, journal des actions sensibles.

Voir docs/03-modele-de-donnees.md. Les montants sont en NUMERIC, jamais en float.
"""

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Currency(Base):
    __tablename__ = "currency"
    __table_args__ = (CheckConstraint("minor_units BETWEEN 0 AND 4", name="minor_units"),)

    code: Mapped[str] = mapped_column(String(3), primary_key=True)
    label: Mapped[str] = mapped_column(String(50))
    minor_units: Mapped[int] = mapped_column(SmallInteger)


class Property(Base):
    __tablename__ = "property"
    __table_args__ = (
        CheckConstraint("commercial_end IS NULL OR commercial_end > commercial_start", name="commercial_period"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    address: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(String(120))
    country: Mapped[str] = mapped_column(String(2), server_default="BJ")
    timezone: Mapped[str] = mapped_column(String(50), server_default="Africa/Porto-Novo")
    default_currency: Mapped[str] = mapped_column(ForeignKey("currency.code"), server_default="XOF")
    commercial_start: Mapped[date | None] = mapped_column(Date)
    commercial_end: Mapped[date | None] = mapped_column(Date)
    airbnb_listing_id: Mapped[str | None] = mapped_column(String(50))
    ical_url_chiffre: Mapped[str | None] = mapped_column(Text)  # secret : jamais renvoyé par l'API
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AppUser(Base):
    __tablename__ = "app_user"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)  # Argon2id, jamais le mot de passe
    is_active: Mapped[bool] = mapped_column(server_default="true")
    failed_count: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Sprint 9 : « proprietaire » (tous les droits) ou « lecteur » (cabinet : lecture seule, expiration, TOTP)
    role: Mapped[str] = mapped_column(String(12), server_default="proprietaire")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    totp_secret_chiffre: Mapped[str | None] = mapped_column(Text)  # secret : jamais renvoyé par l'API
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger)
    organisation: Mapped[str | None] = mapped_column(String(120))

    @property
    def lecteur(self) -> bool:
        return self.role == "lecteur"


class AuditLog(Base):
    """Journal en ajout seul : un trigger PostgreSQL refuse UPDATE et DELETE (migration 0001)."""

    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_log_entity", "entity_type", "entity_id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("app_user.id"))
    ip: Mapped[str | None] = mapped_column(INET)
    action: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[str | None] = mapped_column(String(64))
    entity_id: Mapped[int | None] = mapped_column(BigInteger)
    before: Mapped[dict | None] = mapped_column(JSONB)
    after: Mapped[dict | None] = mapped_column(JSONB)

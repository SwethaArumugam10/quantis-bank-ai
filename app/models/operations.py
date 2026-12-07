import uuid
from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text,
    UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
# Register the referenced table before SQLAlchemy resolves these foreign keys.
from app.models import trade as _trade  # noqa: F401

class StandingInstruction(Base):
    """Mock reference data: where we pay each counterparty, per currency (SSI)."""
    __tablename__ = "standing_instructions"
    __table_args__ = (UniqueConstraint("counterparty", "currency", name="uq_ssi_counterparty_currency"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    counterparty: Mapped[str] = mapped_column(String(120), index=True)
    currency: Mapped[str] = mapped_column(String(3))
    account_number: Mapped[str] = mapped_column(String(34))
    bank_bic: Mapped[str] = mapped_column(String(11))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

class Payment(Base):
    """Mock payment system: one payment instruction per trade."""
    __tablename__ = "payments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    payment_ref: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    trade_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trades.id"), unique=True)
    currency: Mapped[str] = mapped_column(String(3))
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    beneficiary: Mapped[str] = mapped_column(String(120))
    beneficiary_account: Mapped[str] = mapped_column(String(34))
    value_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="INSTRUCTED")  # INSTRUCTED|VALIDATED|REJECTED
    reject_reason: Mapped[str | None] = mapped_column(String(255), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

class Settlement(Base):
    """Mock settlement system: tracks whether funds moved."""
    __tablename__ = "settlements"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    trade_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trades.id"), unique=True)
    expected_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="PENDING")  # PENDING|SETTLED|FAILED
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    failure_reason: Mapped[str | None] = mapped_column(String(255), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

class ExceptionRecord(Base):
    """The exception queue: one row per open problem that a human must resolve."""
    __tablename__ = "exception_records"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    trade_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trades.id"), index=True)
    stage: Mapped[str] = mapped_column(String(30))
    category: Mapped[str] = mapped_column(String(40))
    severity: Mapped[str] = mapped_column(String(10))
    detail: Mapped[str] = mapped_column(Text)
    suggested_action: Mapped[str] = mapped_column(Text)
    explanation: Mapped[str | None] = mapped_column(Text, default=None)
    status: Mapped[str] = mapped_column(String(20), default="OPEN", index=True)  # OPEN|RESOLVED
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    resolved_by: Mapped[str | None] = mapped_column(String(80), default=None)
    resolution_action: Mapped[str | None] = mapped_column(String(20), default=None)
    resolution_note: Mapped[str | None] = mapped_column(Text, default=None)

class Approval(Base):
    """One row per request for human sign-off on a trade."""
    __tablename__ = "approvals"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    trade_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trades.id"), index=True)
    requested_by: Mapped[str] = mapped_column(String(80))  # the maker
    status: Mapped[str] = mapped_column(
        String(20), default="PENDING", index=True
    )  # PENDING | APPROVED | REJECTED | WITHDRAWN
    decided_by: Mapped[str | None] = mapped_column(String(80), default=None)
    decision_comment: Mapped[str | None] = mapped_column(String(500), default=None)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=None,
    )


class TradeRunLease(Base):
    """Lease and persisted retry schedule for one trade workflow."""
    __tablename__ = "trade_run_leases"
    __table_args__ = (
        Index("ix_trade_run_leases_next_attempt_at", "next_attempt_at"),
    )

    trade_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trades.id"),
        primary_key=True,
    )
    owner: Mapped[str | None] = mapped_column(String(80), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempt_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
    )
    next_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=None,
    )
    last_error: Mapped[str | None] = mapped_column(String(80), default=None)
    dead_lettered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=None,
        index=True,
    )
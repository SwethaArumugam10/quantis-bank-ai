import uuid
from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base

class TradeLock(Base):
    """Lease per trade. A row means 'someone is running this workflow until expires_at'."""
    __tablename__ = "trade_locks"

    trade_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64))
    acquired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

class WorkerJob(Base):
    """Per-trade scheduling and retry state for the background worker."""
    __tablename__ = "worker_jobs"

    trade_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trades.id"), primary_key=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(500), default=None)
import logging
import uuid
from datetime import date, datetime, timezone
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.models.operations import Settlement
from app.utils.errors import ConflictError, NotFoundError

logger = logging.getLogger(__name__)

def _dict(s: Settlement) -> dict:
    return {"trade_id": str(s.trade_id), "expected_date": s.expected_date.isoformat(),
            "status": s.status, "failure_reason": s.failure_reason,
            "confirmed_at": s.confirmed_at.isoformat() if s.confirmed_at else None}

class SettlementService:
    """Plays the role of the bank's settlement system."""

    def __init__(self, db: Session):
        self.db = db

    def _find(self, trade_id: uuid.UUID) -> Settlement | None:
        return self.db.scalar(select(Settlement).where(Settlement.trade_id == trade_id))

    def view(self, trade_id: uuid.UUID) -> Settlement:
        row = self._find(trade_id)
        if not row:
            raise NotFoundError("No settlement record exists for this trade")
        return row

    def ensure_settlement(self, trade_id: str, expected_date: str) -> dict:
        tid = uuid.UUID(trade_id)
        existing = self._find(tid)
        if existing:
            return _dict(existing)
        row = Settlement(trade_id=tid, expected_date=date.fromisoformat(expected_date))
        self.db.add(row)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            existing = self._find(tid)
            if existing:
                return _dict(existing)
            raise
        return _dict(row)

    def _pending(self, trade_id: str) -> Settlement:
        row = self._find(uuid.UUID(trade_id))
        if not row:
            raise NotFoundError("No settlement record for this trade yet (run the workflow first)")
        if row.status != "PENDING":
            raise ConflictError(f"Settlement is already {row.status}")
        return row

    def confirm(self, trade_id: str) -> dict:
        """Simulates the confirmation message arriving from the settlement system."""
        row = self._pending(trade_id)
        row.status, row.confirmed_at = "SETTLED", datetime.now(timezone.utc)
        self.db.commit()
        logger.info("settlement confirmed trade=%s", trade_id)
        return _dict(row)

    def fail(self, trade_id: str, reason: str) -> dict:
        row = self._pending(trade_id)
        row.status, row.failure_reason = "FAILED", reason[:255]
        self.db.commit()
        logger.warning("settlement failed trade=%s reason=%s", trade_id, reason)
        return _dict(row)
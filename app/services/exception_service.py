import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.models.operations import ExceptionRecord
from app.services.audit_service import AuditService
from app.services.trade_service import TradeService
from app.utils.errors import BusinessRuleError, ConflictError, NotFoundError

logger = logging.getLogger(__name__)

class ExceptionService:
    def __init__(self, db: Session):
        self.db = db
        self.trades = TradeService(db)

    def list(self, status: str | None, limit: int, offset: int) -> list[ExceptionRecord]:
        stmt = select(ExceptionRecord).order_by(ExceptionRecord.created_at.desc())
        if status:
            stmt = stmt.where(ExceptionRecord.status == status)
        return list(self.db.scalars(stmt.limit(limit).offset(offset)))

    def get(self, exception_id: uuid.UUID) -> ExceptionRecord:
        record = self.db.get(ExceptionRecord, exception_id)
        if not record:
            raise NotFoundError(f"Exception {exception_id} not found")
        return record

    def resolve(self, exception_id: uuid.UUID, action: str, note: str, user: str) -> ExceptionRecord:
        record = self.get(exception_id)
        if record.status != "OPEN":
            raise ConflictError("Exception is already resolved")
        if action == "RETRY" and record.stage not in (
            "verification",
            "payment",
            "worker",
        ):
            raise BusinessRuleError(
                "Only verification and payment exceptions can be retried. "
                "Settlement failures must be cancelled for now.")

        trade = self.trades.get(record.trade_id)
        target = "PENDING_VERIFICATION" if action == "RETRY" else "CANCELLED"
        if trade.status == "EXCEPTION":
            self.trades.transition(
                record.trade_id,
                target,
                commit=False,
                actor=user,
            )

        # The trade restarts or ends, so every open ticket for it is now stale.
        now = datetime.now(timezone.utc)
        open_tickets = self.db.scalars(select(ExceptionRecord).where(
            ExceptionRecord.trade_id == record.trade_id, ExceptionRecord.status == "OPEN"))
        for ticket in open_tickets:
            ticket.status, ticket.resolved_at = "RESOLVED", now
            ticket.resolved_by, ticket.resolution_action, ticket.resolution_note = user, action, note
        AuditService.record(
            self.db,
            "exception.resolved",
            "trade",
            str(record.trade_id),
            actor=user,
            details={
                "exception_id": exception_id,
                "status": "RESOLVED",
                "reason": (
                    "exception_retried"
                    if action == "RETRY"
                    else "exception_cancelled"
                ),
            },
        )
        self.db.commit()
        logger.info("exception resolved trade=%s action=%s by=%s", trade.trade_ref, action, user)
        return record

    def open(
        self,
        trade_id: uuid.UUID,
        stage: str,
        category: str,
        severity: str,
        detail: str,
        suggested_action: str,
        explanation: str | None,
        commit: bool = True,
    ) -> ExceptionRecord:
        trade = self.trades.get(trade_id)
        if trade.status != "EXCEPTION":
            self.trades.transition(trade_id, "EXCEPTION", commit=False)

        # Dedupe: re-running the workflow must not create a second ticket for the same problem.
        record = self.db.scalar(select(ExceptionRecord).where(
            ExceptionRecord.trade_id == trade_id, ExceptionRecord.category == category,
            ExceptionRecord.status == "OPEN"))
        if not record:
            record = ExceptionRecord(
                trade_id=trade_id, stage=stage, category=category, severity=severity,
                detail=detail, suggested_action=suggested_action, explanation=explanation)
            self.db.add(record)
            self.db.flush()
            AuditService.record(
                self.db,
                "exception.opened",
                "trade",
                str(trade_id),
                actor="agent:exception",
                details={
                    "exception_id": record.id,
                    "stage": stage,
                    "category": category,
                    "severity": severity,
                    "llm_model": settings.bedrock_llm_model_id,
                },
            )
        if commit:
            self.db.commit()
        else:
            self.db.flush()
        logger.warning("exception open trade=%s stage=%s category=%s severity=%s",
                       trade.trade_ref, stage, category, severity)
        return record
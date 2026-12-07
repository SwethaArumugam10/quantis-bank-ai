import uuid
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.models.jobs import WorkerJob
from app.models.trade import Trade
from app.services.audit_service import AuditService
from app.utils.retry import backoff_delay

ACTIONABLE_STATUSES = ("VERIFIED", "APPROVED", "PAYMENT_VALIDATED")


class JobService:
    def __init__(
        self,
        db: Session,
        now: Callable[[], datetime] | None = None,
    ):
        self.db = db
        self.now = now or (lambda: datetime.now(timezone.utc))

    def due_trade_ids(self, limit: int) -> list[uuid.UUID]:
        stmt = (
            select(Trade.id)
            .outerjoin(WorkerJob, WorkerJob.trade_id == Trade.id)
            .where(Trade.status.in_(ACTIONABLE_STATUSES))
            .where(
                or_(
                    WorkerJob.trade_id.is_(None),
                    WorkerJob.next_run_at <= self.now(),
                )
            )
            .order_by(Trade.updated_at)
            .limit(limit)
        )
        return list(self.db.scalars(stmt))

    def clear(self, trade_id: uuid.UUID, commit: bool = True) -> None:
        job = self.db.get(WorkerJob, trade_id)
        if job:
            self.db.delete(job)
        if commit:
            self.db.commit()

    def record_success(self, trade_id: uuid.UUID, outcome: str | None) -> None:
        if outcome != "MONITORING_SETTLEMENT":
            self.clear(trade_id)
            return

        job = self.db.get(WorkerJob, trade_id)
        if job is None:
            job = WorkerJob(
                trade_id=trade_id,
                attempts=0,
                next_run_at=self.now(),
            )
            self.db.add(job)
        job.attempts = 0
        job.last_error = None
        job.next_run_at = self.now() + timedelta(
            seconds=settings.worker_settlement_poll_seconds
        )
        self.db.commit()

    def record_failure(self, trade_id: uuid.UUID, error: str) -> bool:
        """Return whether the retry budget is spent and the job should be dead-lettered."""
        job = self.db.get(WorkerJob, trade_id)
        if job is None:
            job = WorkerJob(
                trade_id=trade_id,
                attempts=0,
                next_run_at=self.now(),
            )
            self.db.add(job)

        job.attempts += 1
        job.last_error = error[:500]
        dead = job.attempts >= settings.worker_max_attempts
        if not dead:
            job.next_run_at = self.now() + timedelta(
                seconds=backoff_delay(job.attempts, base=10, cap=600)
            )

        AuditService.record(
            self.db,
            "worker.run_failed",
            "trade",
            str(trade_id),
            actor="worker",
            details={"reason": "workflow_run_failed"},
        )
        self.db.commit()
        return dead

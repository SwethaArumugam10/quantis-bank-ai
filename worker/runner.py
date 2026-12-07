import logging
import threading
from collections.abc import Callable
from datetime import datetime, timezone

from app.agents.exception_rules import classify
from app.config.settings import settings
from app.services.audit_service import AuditService
from app.services.exception_service import ExceptionService
from app.services.job_service import JobService
from app.services.workflow_service import WORKER_ACTOR
from app.utils.correlation import correlation_scope
from app.utils.errors import AppError, RunInProgressError

logger = logging.getLogger(__name__)


def describe(exc: Exception) -> str:
    """Safe text for tickets: never include raw exception internals."""
    if isinstance(exc, AppError):
        return f"{exc.code}: {exc.message}"
    return type(exc).__name__


class Worker:
    def __init__(
        self,
        session_factory,
        workflow_factory: Callable,
        now: Callable[[], datetime] | None = None,
    ):
        self.session_factory = session_factory
        self.workflow_factory = workflow_factory
        self.now = now or (lambda: datetime.now(timezone.utc))
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run_once(self) -> int:
        with self.session_factory() as db:
            ids = JobService(db, self.now).due_trade_ids(settings.worker_batch_size)

        handled = 0
        for trade_id in ids:
            if self._stop.is_set():
                break
            with correlation_scope():
                self._process(trade_id)
            handled += 1
        return handled

    def _process(self, trade_id) -> None:
        try:
            with self.session_factory() as db:
                result = self.workflow_factory(db).run(trade_id, WORKER_ACTOR)
        except RunInProgressError:
            logger.info("worker skip trade=%s (run in progress elsewhere)", trade_id)
            return
        except Exception as exc:
            logger.exception("worker run failed trade=%s", trade_id)
            self._on_failure(trade_id, describe(exc))
            return

        with self.session_factory() as db:
            JobService(db, self.now).record_success(trade_id, result.outcome)

    def _on_failure(self, trade_id, error: str) -> None:
        with self.session_factory() as db:
            dead = JobService(db, self.now).record_failure(trade_id, error)
        if dead:
            self._dead_letter(trade_id, error)

    def _dead_letter(self, trade_id, error: str) -> None:
        info = classify(
            [
                {
                    "name": "workflow_error",
                    "status": "fail",
                    "detail": f"Automated processing failed repeatedly ({error})",
                }
            ]
        )
        with self.session_factory() as db:
            try:
                AuditService.record(
                    db,
                    "worker.dead_lettered",
                    "trade",
                    str(trade_id),
                    actor=WORKER_ACTOR,
                    details={"reason": "workflow_retry_limit_reached"},
                )
                JobService(db, self.now).clear(trade_id, commit=False)
                ExceptionService(db).open(
                    trade_id=trade_id,
                    stage="worker",
                    explanation=None,
                    commit=False,
                    **info,
                )
                db.commit()
                logger.error("worker dead-lettered trade=%s", trade_id)
            except AppError as exc:
                db.rollback()
                JobService(db, self.now).clear(trade_id)
                logger.error(
                    "dead-letter failed trade=%s error_code=%s",
                    trade_id,
                    exc.code,
                )

    def loop(self) -> None:
        logger.info(
            "worker started poll=%ss batch=%s",
            settings.worker_poll_seconds,
            settings.worker_batch_size,
        )
        while not self._stop.is_set():
            try:
                handled = self.run_once()
            except Exception:
                logger.exception("worker tick failed")
                handled = 0
            self._stop.wait(1 if handled else settings.worker_poll_seconds)
        logger.info("worker stopped")

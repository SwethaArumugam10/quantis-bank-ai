from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import select

from app.config.settings import settings
from app.models.audit import AuditEvent
from app.models.jobs import WorkerJob
from app.models.operations import ExceptionRecord
from app.services import job_service
from app.utils.errors import RunInProgressError
from tests.test_trade_agent import _add_trade
from worker.runner import Worker


class MutableClock:
    def __init__(self):
        self.value = datetime.now(timezone.utc)

    def __call__(self):
        return self.value


def _as_utc(value):
    return (
        value.replace(tzinfo=timezone.utc)
        if value.tzinfo is None
        else value.astimezone(timezone.utc)
    )


def test_worker_dead_letters_after_retry_budget_and_audits_job(
    db_session, monkeypatch
):
    from tests.conftest import TestingSession

    trade = _add_trade(db_session, trade_ref="RUNNER-FAIL", status="VERIFIED")
    clock = MutableClock()
    monkeypatch.setattr(settings, "worker_max_attempts", 2)
    monkeypatch.setattr(
        job_service,
        "backoff_delay",
        lambda attempt, base, cap: 5,
    )

    class FailedWorkflow:
        def run(self, trade_id, user):
            raise RuntimeError("private upstream response")

    worker = Worker(
        TestingSession,
        workflow_factory=lambda db: FailedWorkflow(),
        now=clock,
    )

    assert worker.run_once() == 1
    db_session.expire_all()
    job = db_session.get(WorkerJob, trade.id)
    assert job is not None
    assert job.attempts == 1
    clock.value = _as_utc(job.next_run_at) + timedelta(microseconds=1)

    assert worker.run_once() == 1
    db_session.expire_all()

    assert db_session.get(WorkerJob, trade.id) is None
    assert trade.status == "EXCEPTION"
    ticket = db_session.scalar(
        select(ExceptionRecord).where(ExceptionRecord.trade_id == trade.id)
    )
    assert ticket.stage == "worker"
    assert ticket.category == "WORKFLOW_ERROR"
    assert "private upstream response" not in ticket.detail

    events = list(
        db_session.scalars(
            select(AuditEvent)
            .where(AuditEvent.entity_id == str(trade.id))
            .order_by(AuditEvent.id)
        )
    )
    failures = [event for event in events if event.action == "worker.run_failed"]
    [dead_letter] = [
        event for event in events if event.action == "worker.dead_lettered"
    ]
    assert len(failures) == 2
    assert failures[-1].correlation_id == dead_letter.correlation_id
    assert dead_letter.details == {"reason": "workflow_retry_limit_reached"}


def test_worker_skips_run_already_in_progress(db_session):
    from tests.conftest import TestingSession

    trade = _add_trade(db_session, trade_ref="RUNNER-LOCKED", status="VERIFIED")

    class LockedWorkflow:
        def run(self, trade_id, user):
            raise RunInProgressError("already locked")

    worker = Worker(
        TestingSession,
        workflow_factory=lambda db: LockedWorkflow(),
    )

    assert worker.run_once() == 1
    assert db_session.get(WorkerJob, trade.id) is None

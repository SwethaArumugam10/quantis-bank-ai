from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models.audit import AuditEvent
from app.models.jobs import WorkerJob
from app.services.job_service import JobService
from tests.test_trade_agent import _add_trade


def _as_utc(value):
    return (
        value.replace(tzinfo=timezone.utc)
        if value.tzinfo is None
        else value.astimezone(timezone.utc)
    )


def test_due_trade_ids_respects_status_and_next_run_time(db_session):
    now = datetime.now(timezone.utc)
    due_trade = _add_trade(db_session, trade_ref="JOB-DUE", status="VERIFIED")
    future_trade = _add_trade(db_session, trade_ref="JOB-FUTURE", status="APPROVED")
    inactive_trade = _add_trade(db_session, trade_ref="JOB-INACTIVE")
    db_session.add(
        WorkerJob(
            trade_id=future_trade.id,
            attempts=0,
            next_run_at=now + timedelta(minutes=5),
        )
    )
    db_session.commit()

    due_ids = JobService(db_session, now=lambda: now).due_trade_ids(limit=10)

    assert due_trade.id in due_ids
    assert future_trade.id not in due_ids
    assert inactive_trade.id not in due_ids


def test_record_success_schedules_settlement_then_clears_job(db_session):
    now = datetime.now(timezone.utc)
    trade = _add_trade(
        db_session,
        trade_ref="JOB-SETTLEMENT",
        status="PAYMENT_VALIDATED",
    )
    service = JobService(db_session, now=lambda: now)

    service.record_success(trade.id, "MONITORING_SETTLEMENT")
    job = db_session.get(WorkerJob, trade.id)
    assert job is not None
    assert job.attempts == 0
    assert job.last_error is None
    scheduled = job.next_run_at
    scheduled = _as_utc(scheduled)
    assert 119 <= (scheduled - now).total_seconds() <= 121

    service.record_success(trade.id, "SETTLED")
    assert db_session.get(WorkerJob, trade.id) is None


def test_record_failure_persists_retry_and_audits_safe_reason(
    db_session, monkeypatch
):
    now = datetime.now(timezone.utc)
    trade = _add_trade(db_session, trade_ref="JOB-FAILURE", status="VERIFIED")
    monkeypatch.setattr(
        "app.services.job_service.backoff_delay",
        lambda attempt, base, cap: 5,
    )
    service = JobService(db_session, now=lambda: now)

    assert service.record_failure(trade.id, "ExternalServiceError") is False

    job = db_session.get(WorkerJob, trade.id)
    assert job.attempts == 1
    assert job.last_error == "ExternalServiceError"
    assert _as_utc(job.next_run_at) == now + timedelta(seconds=5)

    event = db_session.scalar(
        select(AuditEvent).where(
            AuditEvent.action == "worker.run_failed",
            AuditEvent.entity_id == str(trade.id),
        )
    )
    assert event.actor == "worker"
    assert event.details == {"reason": "workflow_run_failed"}

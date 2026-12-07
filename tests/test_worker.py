from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import pytest
from sqlalchemy import select
from app.config.settings import settings
from app.models.audit import AuditEvent
from app.models.jobs import WorkerJob
from app.models.operations import ExceptionRecord
from app.services.lock_service import RunLockService
from app.services.workflow_service import WorkflowService
from app.utils.errors import ExternalServiceError, RunInProgressError
from tests.conftest import TestingSession
from tests.test_operations_api import _create, wf  # noqa: F401
from tests.test_trade_agent import _add_trade
from worker.runner import Worker

class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)
    def __call__(self):
        return self.t
    def advance(self, **kw):
        self.t += timedelta(**kw)

class FakeService:
    def __init__(self, outcome="MONITORING_SETTLEMENT", error=None):
        self.outcome, self.error, self.calls = outcome, error, []
    def run(self, trade_id, user):
        self.calls.append((trade_id, user))
        if self.error:
            raise self.error
        return SimpleNamespace(outcome=self.outcome)

def make_worker(service, clock):
    return Worker(TestingSession, lambda db: service, now=clock)

def _jobs(db):
    db.expire_all()
    return list(db.scalars(select(WorkerJob)))

def test_only_actionable_trades_are_picked(db_session):
    approved = _add_trade(db_session, trade_ref="A", status="APPROVED")
    _add_trade(db_session, trade_ref="B", status="PENDING_APPROVAL")
    _add_trade(db_session, trade_ref="C", status="PENDING_VERIFICATION")
    svc = FakeService()
    assert make_worker(svc, Clock()).run_once() == 1
    assert svc.calls == [(approved.id, "worker")]

def test_settlement_polling_is_rescheduled(db_session):
    _add_trade(db_session, status="PAYMENT_VALIDATED")
    clock = Clock()
    w = make_worker(FakeService(), clock)
    assert w.run_once() == 1
    assert w.run_once() == 0                      # not due yet
    clock.advance(seconds=settings.worker_settlement_poll_seconds + 1)
    assert w.run_once() == 1

def test_finished_outcome_clears_job(db_session):
    _add_trade(db_session, status="PAYMENT_VALIDATED")
    make_worker(FakeService(outcome="SETTLED"), Clock()).run_once()
    assert _jobs(db_session) == []

def test_failure_backs_off_then_dead_letters(db_session, monkeypatch):
    monkeypatch.setattr(settings, "worker_max_attempts", 2)
    monkeypatch.setattr("app.services.job_service.backoff_delay", lambda *a, **k: 30.0)
    trade = _add_trade(db_session, status="APPROVED")
    clock = Clock()
    w = make_worker(FakeService(error=ExternalServiceError("mcp down")), clock)
    assert w.run_once() == 1                      # attempt 1 fails
    assert w.run_once() == 0                      # backing off
    clock.advance(seconds=31)
    assert w.run_once() == 1                      # attempt 2 fails: dead-letter
    db_session.expire_all()
    assert trade.status == "EXCEPTION"
    ticket = db_session.scalars(select(ExceptionRecord)).one()
    assert ticket.category == "WORKFLOW_ERROR" and ticket.stage == "worker"
    assert _jobs(db_session) == []
    actions = [e.action for e in db_session.scalars(select(AuditEvent).order_by(AuditEvent.id))]
    assert "worker.run_failed" in actions and "worker.dead_lettered" in actions
    assert w.run_once() == 0                      # EXCEPTION is no longer actionable

def test_run_in_progress_is_not_counted_as_failure(db_session):
    _add_trade(db_session, status="APPROVED")
    make_worker(FakeService(error=RunInProgressError("busy")), Clock()).run_once()
    assert _jobs(db_session) == []

# ---- run lock ----
def test_lock_is_exclusive_and_owner_scoped():
    locks = RunLockService(TestingSession)
    assert locks.acquire("t1", "A", 60)
    assert not locks.acquire("t1", "B", 60)
    locks.release("t1", "B")                      # not the owner: no effect
    assert not locks.acquire("t1", "C", 60)
    locks.release("t1", "A")
    assert locks.acquire("t1", "C", 60)

def test_expired_lease_can_be_taken_over():
    locks = RunLockService(TestingSession)
    assert locks.acquire("t2", "A", -5)           # already expired
    assert locks.acquire("t2", "B", 60)

def test_concurrent_run_gets_409_then_succeeds(client, wf, auth_headers):  # noqa: F811
    tina, olga = auth_headers("tina", "trader"), auth_headers("olga", "ops")
    tid = _create(client, tina)
    locks = RunLockService(TestingSession)
    assert locks.acquire(tid, "someone-else", 60)
    r = client.post(f"/api/v1/trades/{tid}/run", headers=olga)
    assert r.status_code == 409 and r.json()["error"]["code"] == "run_in_progress"
    locks.release(tid, "someone-else")
    assert client.post(f"/api/v1/trades/{tid}/run", headers=olga).status_code == 200

class FakeGraph:
    def invoke(self, state):
        return {"outcome": "MONITORING_SETTLEMENT", "trade_status": "PAYMENT_VALIDATED", "events": []}

def test_idle_worker_polls_are_not_audited_but_human_runs_are(db_session):
    trade = _add_trade(db_session)
    svc = WorkflowService(db_session, FakeGraph(), RunLockService(TestingSession))
    count = lambda: len(list(db_session.scalars(select(AuditEvent).filter_by(action="workflow.run"))))
    svc.run(trade.id, "worker")
    assert count() == 0
    svc.run(trade.id, "olga")
    assert count() == 1
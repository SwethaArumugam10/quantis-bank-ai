import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.models.audit import AuditEvent
from app.services.lock_service import RunLockService
from app.services.workflow_service import WorkflowService
from app.utils.errors import NotFoundError, RunInProgressError
from tests.test_trade_agent import _add_trade


class FakeGraph:
    def __init__(self):
        self.calls = []

    def invoke(self, state):
        self.calls.append(state)
        return {
            "outcome": "EXCEPTION_OPEN",
            "trade_status": "EXCEPTION",
            "exception_id": "exception-1",
            "events": ["trade loaded"],
            "checks": [
                {"name": "counterparty", "status": "fail"},
                {"name": "settlement_date", "status": "pass"},
            ],
            "explanation": "",
        }


def test_run_wraps_graph_result(db_session):
    trade = _add_trade(db_session)
    graph = FakeGraph()

    result = WorkflowService(db_session, graph).run(trade.id, "ops-user")

    assert result.trade_id == trade.id
    assert result.outcome == "EXCEPTION_OPEN"
    assert result.trade_status == "EXCEPTION"
    assert result.exception_id == "exception-1"
    assert result.events == ["trade loaded"]
    assert [issue["name"] for issue in result.issues] == ["counterparty"]
    assert result.explanation is None
    assert graph.calls == [{"trade_id": str(trade.id)}]
    event = db_session.scalar(
        select(AuditEvent).where(AuditEvent.action == "workflow.run")
    )
    assert event.actor == "ops-user"
    assert event.entity_id == str(trade.id)
    assert event.details == {"status": "EXCEPTION_OPEN"}


def test_run_rejects_missing_trade_before_invoking_graph(db_session):
    graph = FakeGraph()

    with pytest.raises(NotFoundError):
        WorkflowService(db_session, graph).run(uuid.uuid4(), "ops-user")

    assert graph.calls == []


def test_run_rejects_a_trade_with_an_active_lease(db_session):
    trade = _add_trade(db_session)
    graph = FakeGraph()
    locks = RunLockService(sessionmaker(bind=db_session.get_bind()))
    assert locks.acquire(str(trade.id), "another-run", 60)

    with pytest.raises(RunInProgressError) as error:
        WorkflowService(db_session, graph).run(trade.id, "ops-user")

    assert error.value.status_code == 409
    assert error.value.code == "run_in_progress"
    assert graph.calls == []
    locks.release(str(trade.id), "another-run")


def test_worker_settlement_poll_does_not_create_run_audit(db_session):
    trade = _add_trade(db_session)

    class PaymentValidatedGraph:
        def invoke(self, state):
            return {
                "outcome": "MONITORING_SETTLEMENT",
                "trade_status": "PAYMENT_VALIDATED",
                "checks": [],
            }

    WorkflowService(db_session, PaymentValidatedGraph()).run(trade.id, "worker")
    event = db_session.scalar(
        select(AuditEvent).where(
            AuditEvent.action == "workflow.run",
            AuditEvent.entity_id == str(trade.id),
        )
    )
    assert event is None


def test_awaiting_approval_starts_configured_gate(db_session):
    trade = _add_trade(db_session)

    class AwaitingApprovalGraph:
        def invoke(self, state):
            return {
                "outcome": "AWAITING_APPROVAL",
                "trade_status": "PENDING_APPROVAL",
                "checks": [],
            }

    class RecordingGate:
        def __init__(self):
            self.started = []

        def start(self, trade_id):
            self.started.append(trade_id)

    gate = RecordingGate()
    result = WorkflowService(db_session, AwaitingApprovalGraph(), gate=gate).run(
        trade.id,
        "olga",
    )

    assert result.outcome == "AWAITING_APPROVAL"
    assert gate.started == [trade.id]


def test_approval_gate_failure_does_not_fail_workflow_run(db_session, caplog):
    trade = _add_trade(db_session)

    class AwaitingApprovalGraph:
        def invoke(self, state):
            return {
                "outcome": "AWAITING_APPROVAL",
                "trade_status": "PENDING_APPROVAL",
                "checks": [],
            }

    class FailingGate:
        def start(self, trade_id):
            raise RuntimeError("checkpoint unavailable")

    result = WorkflowService(db_session, AwaitingApprovalGraph(), gate=FailingGate()).run(
        trade.id,
        "olga",
    )

    assert result.outcome == "AWAITING_APPROVAL"
    assert "approval gate start failed" in caplog.text

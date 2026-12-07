import pytest
from langgraph.checkpoint.memory import InMemorySaver
from types import SimpleNamespace
from app.agents.approval_gate import ApprovalGate
from app.models.schemas import DecisionRequest
from app.utils.errors import ForbiddenError
from tests.test_trade_agent import _add_trade

APPROVE = DecisionRequest(decision="APPROVE", comment="ok")
ALEX = SimpleNamespace(username="alex")
BOB = SimpleNamespace(username="bob")

def _pending(db, **over):
    return _add_trade(db, status="PENDING_APPROVAL", created_by="tina", **over)

def test_start_pauses_and_trade_stays_pending(db_session):
    trade = _pending(db_session)
    gate = ApprovalGate(db_session, InMemorySaver())
    assert gate.start(trade.id) is True
    assert gate.is_waiting(trade.id)
    assert trade.status == "PENDING_APPROVAL"

def test_start_is_idempotent(db_session):
    trade = _pending(db_session)
    gate = ApprovalGate(db_session, InMemorySaver())
    gate.start(trade.id)
    assert gate.start(trade.id) is True and gate.is_waiting(trade.id)

def test_resume_applies_decision(db_session):
    trade = _pending(db_session)
    gate = ApprovalGate(db_session, InMemorySaver())
    gate.start(trade.id)
    result = gate.resume(trade.id, APPROVE, ALEX)
    assert result.status == "APPROVED"
    assert not gate.is_waiting(trade.id)

def test_pause_lives_in_checkpointer_not_in_the_gate_object(db_session):
    trade = _pending(db_session)
    saver = InMemorySaver()
    ApprovalGate(db_session, saver).start(trade.id)
    fresh = ApprovalGate(db_session, saver)            # a "restarted" process sharing the store
    assert fresh.is_waiting(trade.id)
    assert fresh.resume(trade.id, APPROVE, ALEX).status == "APPROVED"

def test_maker_checker_denial_keeps_thread_paused(db_session):
    trade = _add_trade(db_session, status="PENDING_APPROVAL", created_by="alex")
    gate = ApprovalGate(db_session, InMemorySaver())
    gate.start(trade.id)
    with pytest.raises(ForbiddenError):
        gate.resume(trade.id, APPROVE, ALEX)           # the maker tries to approve
    assert gate.is_waiting(trade.id)                   # still paused
    assert gate.resume(trade.id, APPROVE, BOB).status == "APPROVED"

def test_resume_without_thread_returns_none(db_session):
    trade = _pending(db_session)
    assert ApprovalGate(db_session, InMemorySaver()).resume(trade.id, APPROVE, ALEX) is None

def test_non_pending_trade_does_not_pause(db_session):
    trade = _add_trade(db_session, status="VERIFIED")
    gate = ApprovalGate(db_session, InMemorySaver())
    assert gate.start(trade.id) is False
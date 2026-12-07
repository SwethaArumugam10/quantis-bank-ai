import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.agents.workflow import TradeWorkflow
from app.models.audit import AuditEvent
from app.models.operations import ExceptionRecord, Payment, Settlement, StandingInstruction
from app.services.payment_service import PaymentService
from app.services.settlement_service import SettlementService
from app.utils.errors import NotFoundError
from tests.test_trade_agent import FakeLLM, FakeRetriever, _add_trade

BEFORE_CUTOFF = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)
AFTER_CUTOFF = datetime(2026, 12, 7, 16, 1, tzinfo=timezone.utc)

def _graph(db, llm=None, now=BEFORE_CUTOFF):
    return TradeWorkflow(db, FakeRetriever(), llm or FakeLLM(), PaymentService(db),
                         SettlementService(db), now=lambda: now).build()

def _run(graph, trade):
    return graph.invoke({"trade_id": str(trade.id)})

def _all(db, model):
    return list(db.scalars(select(model)))

@pytest.fixture
def ssi(db_session):
    db_session.add(StandingInstruction(counterparty="Barclays", currency="EUR",
                   account_number="MOCK-BARC-EUR-0001", bank_bic="MOCKGB2L", is_active=True))
    db_session.commit()

def test_clean_trade_flows_to_settlement_monitoring(db_session, ssi):
    trade = _add_trade(db_session)
    result = _run(_graph(db_session), trade)
    assert result["outcome"] == "MONITORING_SETTLEMENT"
    assert trade.status == "PAYMENT_VALIDATED"
    payment_transition = db_session.scalar(
        select(AuditEvent).where(AuditEvent.to_status == "PAYMENT_VALIDATED")
    )
    assert payment_transition.actor == "agent:payment"
    payments = _all(db_session, Payment)
    assert len(payments) == 1 and payments[0].status == "VALIDATED"
    assert _all(db_session, Settlement)[0].status == "PENDING"

def test_rerunning_is_idempotent(db_session, ssi):
    trade = _add_trade(db_session)
    graph = _graph(db_session)
    _run(graph, trade)
    second = _run(graph, trade)
    assert second["outcome"] == "MONITORING_SETTLEMENT"
    assert len(_all(db_session, Payment)) == 1 and len(_all(db_session, Settlement)) == 1

def test_rejected_payment_is_amended_in_place(db_session, ssi):
    trade = _add_trade(db_session)
    service = PaymentService(db_session)
    trade_data = {
        "trade_id": str(trade.id),
        "trade_ref": trade.trade_ref,
        "counterparty": trade.counterparty,
        "currency": trade.currency,
        "notional": str(trade.notional),
        "settlement_date": trade.settlement_date.isoformat(),
    }

    original = service.create_payment(trade_data)
    service.set_status(original["payment_ref"], "REJECTED", "Outdated account")
    instruction = db_session.scalar(select(StandingInstruction))
    instruction.account_number = "MOCK-BARC-EUR-0002"
    db_session.commit()

    amended = service.create_payment({
        **trade_data,
        "notional": "2000000.00",
        "settlement_date": "2026-12-08",
    })

    assert amended["payment_ref"] == original["payment_ref"]
    assert amended["amount"] == "2000000.00"
    assert amended["beneficiary_account"] == "MOCK-BARC-EUR-0002"
    assert amended["value_date"] == "2026-12-08"
    assert amended["status"] == "INSTRUCTED"
    assert amended["reject_reason"] is None
    assert len(_all(db_session, Payment)) == 1

def test_confirmation_settles_trade(db_session, ssi):
    trade = _add_trade(db_session)
    graph = _graph(db_session)
    _run(graph, trade)
    assert PaymentService(db_session).view(trade.id).trade_id == trade.id
    assert SettlementService(db_session).view(trade.id).trade_id == trade.id
    SettlementService(db_session).confirm(str(trade.id))
    assert _run(graph, trade)["outcome"] == "SETTLED"
    assert trade.status == "SETTLED"
    settlement_transition = db_session.scalar(
        select(AuditEvent).where(AuditEvent.to_status == "SETTLED")
    )
    assert settlement_transition.actor == "agent:settlement"

def test_read_helpers_raise_when_records_are_missing(db_session):
    trade_id = uuid.uuid4()

    with pytest.raises(NotFoundError, match="No payment exists for this trade"):
        PaymentService(db_session).view(trade_id)
    with pytest.raises(NotFoundError, match="No settlement record exists for this trade"):
        SettlementService(db_session).view(trade_id)

def test_overdue_settlement_opens_exception(db_session, ssi):
    trade = _add_trade(db_session)
    _run(_graph(db_session), trade)
    result = _run(_graph(db_session, now=AFTER_CUTOFF), trade)
    assert result["outcome"] == "EXCEPTION_OPEN" and trade.status == "EXCEPTION"
    record = _all(db_session, ExceptionRecord)[0]
    assert record.category == "FAILED_SETTLEMENT" and record.stage == "settlement"
    assert _all(db_session, Settlement)[0].status == "FAILED"

def test_missing_ssi_opens_exception_and_no_payment(db_session):
    trade = _add_trade(db_session)
    result = _run(_graph(db_session), trade)
    assert result["outcome"] == "EXCEPTION_OPEN"
    assert _all(db_session, Payment) == []
    record = _all(db_session, ExceptionRecord)[0]
    assert record.category == "STANDING_INSTRUCTION" and record.stage == "payment"

def test_large_trade_waits_then_resumes_after_approval(db_session, ssi):
    trade = _add_trade(db_session, notional=Decimal("8000000"))
    graph = _graph(db_session)
    assert _run(graph, trade)["outcome"] == "AWAITING_APPROVAL"
    assert _all(db_session, Payment) == []
    trade.status = "APPROVED"            # what the approver endpoint does
    db_session.commit()
    assert _run(graph, trade)["outcome"] == "MONITORING_SETTLEMENT"
    assert trade.status == "PAYMENT_VALIDATED"

def test_verification_failure_reuses_explanation(db_session, ssi):
    trade = _add_trade(db_session, counterparty="ShadyCo Ltd")
    llm = FakeLLM()
    result = _run(_graph(db_session, llm=llm), trade)
    assert result["outcome"] == "EXCEPTION_OPEN"
    assert llm.calls == 1                # trade agent explained; exception agent reused it
    assert _all(db_session, ExceptionRecord)[0].category == "COUNTERPARTY"

def test_exception_is_not_duplicated_on_rerun(db_session):
    trade = _add_trade(db_session)
    graph = _graph(db_session)
    _run(graph, trade)
    _run(graph, trade)
    assert len(_all(db_session, ExceptionRecord)) == 1

def test_cancelled_trade_is_not_actionable(db_session, ssi):
    trade = _add_trade(db_session)
    trade.status = "CANCELLED"
    db_session.commit()
    assert _run(_graph(db_session), trade)["outcome"] == "NOT_ACTIONABLE"
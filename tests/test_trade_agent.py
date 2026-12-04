from datetime import date
from decimal import Decimal
import pytest
from app.agents.rules import decide_status, run_trade_checks
from app.agents.trade_agent import TradeVerificationAgent
from app.models.trade import Trade
from app.rag.vector_store import SearchHit
from app.utils.errors import ExternalServiceError

def _trade_dict(**over):
    base = {"trade_ref": "T1", "trade_type": "FX_SPOT", "counterparty": "Barclays", "currency": "EUR",
            "notional": "1000000.00", "trade_date": "2026-12-03", "settlement_date": "2026-12-07"}
    return {**base, **over}

def _status(**over):
    return decide_status(run_trade_checks(_trade_dict(**over)))

def test_clean_trade_verified():
    assert _status() == "VERIFIED"

def test_weekend_settlement_is_exception():
    assert _status(settlement_date="2026-12-05") == "EXCEPTION"

def test_unapproved_counterparty_is_exception():
    assert _status(counterparty="ShadyCo Ltd") == "EXCEPTION"

def test_large_notional_needs_approval():
    assert _status(notional="8000000.00") == "PENDING_APPROVAL"

def test_non_standard_cycle_needs_review():
    assert _status(settlement_date="2026-12-08") == "PENDING_APPROVAL"

# ---- agent with fakes ----
class FakeRetriever:
    def __init__(self, fail=False):
        self.calls, self.fail = 0, fail
    def retrieve(self, query, k=5, doc_type=None):
        self.calls += 1
        if self.fail:
            raise ExternalServiceError("down")
        return [SearchHit("fx:0", "Over USD 5,000,000 needs approval.", 0.9, {"doc_id": "fx", "title": "FX Policy"})]

class FakeLLM:
    def __init__(self, fail=False):
        self.calls, self.fail = 0, fail
    def generate(self, system, user):
        self.calls += 1
        if self.fail:
            raise ExternalServiceError("down")
        return "Notional exceeds the limit [1].", {}

def _add_trade(db, **over):
    fields = dict(trade_ref="T1", trade_type="FX_SPOT", counterparty="Barclays", currency="EUR",
                  notional=Decimal("1000000"), price=Decimal("1.08"),
                  trade_date=date(2026, 12, 3), settlement_date=date(2026, 12, 7))
    trade = Trade(**{**fields, **over})
    db.add(trade)
    db.commit()
    return trade

# Clean trades are persisted without calling policy retrieval or the LLM.
def test_clean_trade_skips_rag_and_llm(db_session):
    trade = _add_trade(db_session)
    r, llm = FakeRetriever(), FakeLLM()
    result = TradeVerificationAgent(db_session, r, llm).build().invoke({"trade_id": str(trade.id)})
    assert result["new_status"] == "VERIFIED" and trade.status == "VERIFIED"
    assert r.calls == 0 and llm.calls == 0

def test_large_trade_is_explained_and_pending(db_session):
    trade = _add_trade(db_session, notional=Decimal("8000000"))
    result = TradeVerificationAgent(db_session, FakeRetriever(), FakeLLM()).build().invoke({"trade_id": str(trade.id)})
    assert trade.status == "PENDING_APPROVAL"
    assert "[1]" in result["explanation"]

def test_llm_failure_does_not_change_decision(db_session):
    trade = _add_trade(db_session, counterparty="ShadyCo Ltd")
    result = TradeVerificationAgent(db_session, FakeRetriever(fail=True), FakeLLM(fail=True)).build().invoke({"trade_id": str(trade.id)})
    assert trade.status == "EXCEPTION"
    assert "unavailable" in result["explanation"]

def test_cannot_verify_twice(db_session):
    trade = _add_trade(db_session)
    graph = TradeVerificationAgent(db_session, FakeRetriever(), FakeLLM()).build()
    graph.invoke({"trade_id": str(trade.id)})
    with pytest.raises(Exception):
        graph.invoke({"trade_id": str(trade.id)})
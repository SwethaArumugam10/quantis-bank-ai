import asyncio
import json

import pytest
from sqlalchemy import select

from app.agents.investigator import DirectInvestigationGateway, Investigator
from app.agents.workflow import TradeWorkflow
from app.config.settings import settings
from app.mcp import common
from app.mcp.servers import trade_server
from app.models.operations import ExceptionRecord, StandingInstruction
from app.services.investigation_service import InvestigationService
from app.services.payment_service import PaymentService
from app.services.settlement_service import SettlementService
from app.utils.errors import ExternalServiceError
from tests.conftest import TestingSession
from tests.test_trade_agent import FakeLLM, FakeRetriever, _add_trade


def tool_use(name, use_id="u1", **tool_input):
    return {
        "output": {
            "message": {
                "role": "assistant",
                "content": [
                    {
                        "toolUse": {
                            "toolUseId": use_id,
                            "name": name,
                            "input": tool_input,
                        }
                    }
                ],
            }
        },
        "stopReason": "tool_use",
    }


def final(text):
    return {
        "output": {
            "message": {"role": "assistant", "content": [{"text": text}]}
        },
        "stopReason": "end_turn",
    }


class ScriptedLLM:
    def __init__(self, *responses):
        self.responses, self.calls, self.messages = list(responses), 0, None

    def converse(self, system, messages, tool_config=None):
        self.calls += 1
        self.messages = messages
        if not self.responses:
            raise ExternalServiceError("down")
        return self.responses.pop(0)


class RecordingGateway:
    def __init__(self):
        self.calls = []

    def call(self, tool, trade_id):
        self.calls.append((tool, trade_id))
        return {"status": "REJECTED"}


FAILING = [{"name": "payment_amount", "status": "fail", "detail": "mismatch"}]


def test_model_picks_a_tool_and_returns_findings():
    llm = ScriptedLLM(tool_use("get_trade_payment"), final("Payment was rejected."))
    gateway = RecordingGateway()

    text, used = Investigator(llm, gateway).investigate("TRADE-1", FAILING)

    assert text == "Payment was rejected."
    assert used == ["get_trade_payment"]
    assert gateway.calls == [("get_trade_payment", "TRADE-1")]
    assert llm.messages[2]["content"][0]["toolResult"]["toolUseId"] == "u1"


def test_model_cannot_choose_the_trade():
    llm = ScriptedLLM(
        tool_use("get_trade", trade_id="SOMEONE-ELSE"),
        final("ok"),
    )
    gateway = RecordingGateway()

    Investigator(llm, gateway).investigate("TRADE-1", FAILING)

    assert gateway.calls == [("get_trade", "TRADE-1")]


def test_disallowed_tool_is_refused():
    llm = ScriptedLLM(tool_use("approve_trade"), final("could not check"))
    gateway = RecordingGateway()

    Investigator(llm, gateway).investigate("TRADE-1", FAILING)

    assert gateway.calls == []
    assert llm.messages[2]["content"][0]["toolResult"]["status"] == "error"


def test_step_limit_stops_a_looping_model():
    llm = ScriptedLLM(*[tool_use("get_trade", f"u{index}") for index in range(10)])
    gateway = RecordingGateway()

    text, _ = Investigator(llm, gateway).investigate("TRADE-1", FAILING)

    assert text == ""
    assert llm.calls == settings.investigator_max_steps
    assert len(gateway.calls) == 1


def test_llm_outage_returns_no_findings():
    result = Investigator(ScriptedLLM(), RecordingGateway()).investigate("T", FAILING)

    assert result == ("", [])


def test_exception_ticket_includes_findings(db_session):
    trade = _add_trade(db_session)
    llm = ScriptedLLM(
        tool_use("get_trade_payment"),
        final("No payment exists for this trade."),
    )
    investigator = Investigator(
        llm, DirectInvestigationGateway(InvestigationService(db_session))
    )
    graph = TradeWorkflow(
        db_session,
        FakeRetriever(),
        FakeLLM(),
        PaymentService(db_session),
        SettlementService(db_session),
        investigator=investigator,
    ).build()

    result = graph.invoke({"trade_id": str(trade.id)})
    record = db_session.scalars(select(ExceptionRecord)).first()

    assert result["outcome"] == "EXCEPTION_OPEN"
    assert "Investigation: No payment exists" in record.explanation
    assert any("investigated" in event for event in result["events"])


@pytest.fixture
def use_test_db(monkeypatch):
    monkeypatch.setattr(common, "SessionLocal", TestingSession)


def test_payment_view_masks_account(db_session):
    db_session.add(
        StandingInstruction(
            counterparty="Barclays",
            currency="EUR",
            account_number="MOCK-BARC-EUR-0001",
            bank_bic="MOCKGB2L",
            is_active=True,
        )
    )
    db_session.commit()
    trade = _add_trade(db_session)
    PaymentService(db_session).create_payment(
        {
            "trade_id": str(trade.id),
            "trade_ref": "T1",
            "counterparty": "Barclays",
            "currency": "EUR",
            "notional": "1000000.00",
            "settlement_date": "2026-12-07",
        }
    )

    view = InvestigationService(db_session).get_trade_payment(str(trade.id))

    assert view["beneficiary_account"] == "****0001"


def test_trade_server_exposes_only_read_tools():
    tools = asyncio.run(trade_server.mcp.list_tools())
    names = {tool.name for tool in tools}

    assert names == {
        "get_trade",
        "get_trade_payment",
        "get_trade_settlement",
        "get_exception_history",
    }


def test_trade_tool_envelopes(db_session, use_test_db):
    trade = _add_trade(db_session)

    result = json.loads(trade_server.get_trade(str(trade.id)))
    assert result["ok"] and result["data"]["status"] == "PENDING_VERIFICATION"

    missing = json.loads(
        trade_server.get_trade("00000000-0000-0000-0000-000000000000")
    )
    assert missing["error"]["code"] == "not_found"

    bad = json.loads(trade_server.get_trade("not-a-uuid"))
    assert bad["error"]["code"] == "business_rule_violation"

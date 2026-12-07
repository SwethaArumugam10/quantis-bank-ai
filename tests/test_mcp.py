import asyncio
import json

import pytest

from app.mcp import common
from app.mcp.gateways import MCPPaymentGateway
from app.mcp.servers import payment_server, settlement_server, trade_server
from app.models.operations import StandingInstruction
from app.utils.errors import ConflictError, ExternalServiceError, NotFoundError
from tests.conftest import TestingSession
from tests.test_trade_agent import _add_trade


@pytest.fixture(autouse=True)
def use_test_db(monkeypatch):
    monkeypatch.setattr(common, "SessionLocal", TestingSession)


def _seed_ssi(db):
    db.add(
        StandingInstruction(
            counterparty="Barclays",
            currency="EUR",
            account_number="MOCK-BARC-EUR-0001",
            bank_bic="MOCKGB2L",
            is_active=True,
        )
    )
    db.commit()


def test_get_standing_instruction_tool(db_session):
    _seed_ssi(db_session)

    result = json.loads(payment_server.get_standing_instruction("Barclays", "EUR"))
    assert result["ok"]
    assert result["data"]["account_number"] == "MOCK-BARC-EUR-0001"
    assert json.loads(
        payment_server.get_standing_instruction("Barclays", "JPY")
    ) == {"ok": True, "data": None}


def test_create_payment_tool_is_idempotent(db_session):
    _seed_ssi(db_session)
    trade = _add_trade(db_session)
    args = {
        "trade_id": str(trade.id),
        "trade_ref": "T1",
        "counterparty": "Barclays",
        "currency": "EUR",
        "notional": "1000000.00",
        "settlement_date": "2026-12-07",
    }

    first = json.loads(payment_server.create_payment(**args))
    second = json.loads(payment_server.create_payment(**args))

    assert first["ok"]
    assert first["data"]["payment_ref"] == second["data"]["payment_ref"]


def test_business_errors_come_back_as_envelopes(db_session):
    result = json.loads(payment_server.set_payment_status("PAY-NOPE", "VALIDATED"))

    assert result == {
        "ok": False,
        "error": {
            "code": "not_found",
            "message": "Payment PAY-NOPE not found",
        },
    }


def test_settlement_tools(db_session):
    trade = _add_trade(db_session)

    created = json.loads(
        settlement_server.ensure_settlement(str(trade.id), "2026-12-07")
    )
    assert created["data"]["status"] == "PENDING"

    failed = json.loads(
        settlement_server.mark_settlement_failed(str(trade.id), "no funds")
    )
    assert failed["data"]["status"] == "FAILED"

    again = json.loads(
        settlement_server.mark_settlement_failed(str(trade.id), "again")
    )
    assert again["error"]["code"] == "conflict"


def test_no_confirm_tool_is_exposed():
    tools = asyncio.run(settlement_server.mcp.list_tools())
    names = {tool.name for tool in tools}
    assert names == {"ensure_settlement", "mark_settlement_failed"}


def test_trade_server_tools_are_read_only(db_session):
    trade = _add_trade(db_session)
    trade_id = str(trade.id)

    details = json.loads(trade_server.get_trade(trade_id))
    assert details["ok"]
    assert details["data"]["trade_ref"] == "T1"
    assert json.loads(trade_server.get_trade_payment(trade_id)) == {
        "ok": True,
        "data": None,
    }
    assert json.loads(trade_server.get_trade_settlement(trade_id)) == {
        "ok": True,
        "data": None,
    }
    assert json.loads(trade_server.get_exception_history(trade_id)) == {
        "ok": True,
        "data": [],
    }
    assert trade.status == "PENDING_VERIFICATION"


def test_trade_server_exposes_only_read_tools():
    tools = asyncio.run(trade_server.mcp.list_tools())
    assert {tool.name for tool in tools} == {
        "get_trade",
        "get_trade_payment",
        "get_trade_settlement",
        "get_exception_history",
    }


class FakeClient:
    def __init__(self, exc):
        self.exc = exc

    def call(self, tool, arguments):
        raise self.exc


@pytest.mark.parametrize(
    "exc",
    [NotFoundError("x"), ConflictError("x"), ExternalServiceError("x")],
)
def test_gateway_propagates_domain_errors(exc):
    gateway = MCPPaymentGateway(client=FakeClient(exc))

    with pytest.raises(type(exc)):
        gateway.get_standing_instruction("Barclays", "EUR")

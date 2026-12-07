from app.agents import factory
from app.agents.investigator import DirectInvestigationGateway, Investigator
from app.mcp.client import HTTPMCPClient, MCPClient
from app.mcp.gateways import (
    MCPInvestigationGateway,
    MCPPaymentGateway,
    MCPSettlementGateway,
    PAYMENT_SERVER,
    SETTLEMENT_SERVER,
    TRADE_SERVER,
)
from app.rag.llm import NovaClient
from app.services.investigation_service import InvestigationService
from app.services.payment_service import PaymentService
from app.services.settlement_service import SettlementService


def test_make_gateways_defaults_to_local_services(monkeypatch, db_session):
    monkeypatch.setattr(factory.settings, "use_mcp", False)

    payments, settlements = factory.make_gateways(db_session)

    assert isinstance(payments, PaymentService)
    assert isinstance(settlements, SettlementService)


def test_make_gateways_selects_mcp_clients_when_enabled(monkeypatch, db_session):
    monkeypatch.setattr(factory.settings, "use_mcp", True)

    payments, settlements = factory.make_gateways(db_session)

    assert isinstance(payments, MCPPaymentGateway)
    assert isinstance(settlements, MCPSettlementGateway)
    assert isinstance(payments.client, MCPClient)
    assert isinstance(settlements.client, MCPClient)
    assert payments.client.server_module == PAYMENT_SERVER
    assert settlements.client.server_module == SETTLEMENT_SERVER


def test_make_investigator_is_disabled_by_default(monkeypatch, db_session):
    monkeypatch.setattr(factory.settings, "investigator_enabled", False)

    assert factory.make_investigator(db_session, NovaClient(client=object())) is None


def test_make_investigator_uses_local_readonly_gateway(monkeypatch, db_session):
    monkeypatch.setattr(factory.settings, "investigator_enabled", True)
    monkeypatch.setattr(factory.settings, "use_mcp", False)
    llm = NovaClient(client=object())

    investigator = factory.make_investigator(db_session, llm)

    assert isinstance(investigator, Investigator)
    assert investigator.llm is llm
    assert isinstance(investigator.gateway, DirectInvestigationGateway)
    assert isinstance(investigator.gateway.service, InvestigationService)


def test_make_investigator_uses_mcp_gateway_when_enabled(monkeypatch, db_session):
    monkeypatch.setattr(factory.settings, "investigator_enabled", True)
    monkeypatch.setattr(factory.settings, "use_mcp", True)
    monkeypatch.setattr(factory.settings, "mcp_trade_url", "")

    investigator = factory.make_investigator(db_session, NovaClient(client=object()))

    assert isinstance(investigator, Investigator)
    assert isinstance(investigator.gateway, MCPInvestigationGateway)
    assert isinstance(investigator.gateway.client, MCPClient)
    assert investigator.gateway.client.server_module == TRADE_SERVER


def test_make_investigator_uses_http_when_trade_url_is_configured(
    monkeypatch, db_session
):
    monkeypatch.setattr(factory.settings, "investigator_enabled", True)
    monkeypatch.setattr(factory.settings, "use_mcp", True)
    monkeypatch.setattr(factory.settings, "mcp_trade_url", "http://localhost:8002/mcp")
    monkeypatch.setattr(factory.settings, "mcp_trade_token", "test-token")

    investigator = factory.make_investigator(db_session, NovaClient(client=object()))

    assert isinstance(investigator.gateway, MCPInvestigationGateway)
    assert isinstance(investigator.gateway.client, HTTPMCPClient)
    assert investigator.gateway.client.url == "http://localhost:8002/mcp"
    assert investigator.gateway.client.headers == {
        "Authorization": "Bearer test-token"
    }

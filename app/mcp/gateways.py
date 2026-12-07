from app.config.settings import settings
from app.mcp.client import HTTPMCPClient, MCPClient

PAYMENT_SERVER = "app.mcp.servers.payment_server"
SETTLEMENT_SERVER = "app.mcp.servers.settlement_server"
TRADE_SERVER = "app.mcp.servers.trade_server"


class MCPPaymentGateway:
    def __init__(self, client: MCPClient | None = None):
        self.client = client or MCPClient(PAYMENT_SERVER)

    def get_standing_instruction(self, counterparty: str, currency: str) -> dict | None:
        return self.client.call(
            "get_standing_instruction",
            {"counterparty": counterparty, "currency": currency},
        )

    def create_payment(self, trade: dict) -> dict:
        keys = (
            "trade_id",
            "trade_ref",
            "counterparty",
            "currency",
            "notional",
            "settlement_date",
        )
        return self.client.call("create_payment", {key: trade[key] for key in keys})

    def set_status(
        self, payment_ref: str, status: str, reason: str | None = None
    ) -> dict:
        args = {"payment_ref": payment_ref, "status": status}
        if reason:
            args["reason"] = reason
        return self.client.call("set_payment_status", args)


class MCPSettlementGateway:
    def __init__(self, client: MCPClient | None = None):
        self.client = client or MCPClient(SETTLEMENT_SERVER)

    def ensure_settlement(self, trade_id: str, expected_date: str) -> dict:
        return self.client.call(
            "ensure_settlement",
            {"trade_id": trade_id, "expected_date": expected_date},
        )

    def fail(self, trade_id: str, reason: str) -> dict:
        return self.client.call(
            "mark_settlement_failed",
            {"trade_id": trade_id, "reason": reason},
        )


class MCPInvestigationGateway:
    def __init__(self, client: MCPClient | None = None):
        if client is None:
            client = (
                HTTPMCPClient(settings.mcp_trade_url, settings.mcp_trade_token)
                if settings.mcp_trade_url
                else MCPClient(TRADE_SERVER)
            )
        self.client = client

    def call(self, tool: str, trade_id: str):
        return self.client.call(tool, {"trade_id": trade_id})

from app.mcp.gateways import MCPInvestigationGateway, MCPPaymentGateway, MCPSettlementGateway


class FakeMCPClient:
    def __init__(self):
        self.calls = []

    def call(self, tool, arguments):
        self.calls.append((tool, arguments))
        return {"result": "ok"}


def test_payment_gateway_maps_calls_and_arguments():
    client = FakeMCPClient()
    gateway = MCPPaymentGateway(client)

    assert gateway.get_standing_instruction("Barclays", "EUR") == {"result": "ok"}
    trade = {
        "trade_id": "id",
        "trade_ref": "ref",
        "counterparty": "Barclays",
        "currency": "EUR",
        "notional": "1000.00",
        "settlement_date": "2026-12-07",
        "ignored": "value",
    }
    gateway.create_payment(trade)
    gateway.set_status("PAY-1", "VALIDATED")
    gateway.set_status("PAY-2", "REJECTED", "stale SSI")

    assert client.calls == [
        (
            "get_standing_instruction",
            {"counterparty": "Barclays", "currency": "EUR"},
        ),
        (
            "create_payment",
            {
                "trade_id": "id",
                "trade_ref": "ref",
                "counterparty": "Barclays",
                "currency": "EUR",
                "notional": "1000.00",
                "settlement_date": "2026-12-07",
            },
        ),
        ("set_payment_status", {"payment_ref": "PAY-1", "status": "VALIDATED"}),
        (
            "set_payment_status",
            {
                "payment_ref": "PAY-2",
                "status": "REJECTED",
                "reason": "stale SSI",
            },
        ),
    ]


def test_settlement_gateway_maps_calls():
    client = FakeMCPClient()
    gateway = MCPSettlementGateway(client)

    assert gateway.ensure_settlement("trade-id", "2026-12-07") == {"result": "ok"}
    gateway.fail("trade-id", "cutoff passed")

    assert client.calls == [
        (
            "ensure_settlement",
            {"trade_id": "trade-id", "expected_date": "2026-12-07"},
        ),
        (
            "mark_settlement_failed",
            {"trade_id": "trade-id", "reason": "cutoff passed"},
        ),
    ]


def test_investigation_gateway_forwards_tool_and_trade_id():
    client = FakeMCPClient()
    gateway = MCPInvestigationGateway(client)

    assert gateway.call("get_trade", "trade-id") == {"result": "ok"}
    assert client.calls == [("get_trade", {"trade_id": "trade-id"})]

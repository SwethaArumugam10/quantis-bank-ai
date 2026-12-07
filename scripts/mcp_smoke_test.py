import json

from app.config.settings import settings
from app.mcp.client import HTTPMCPClient, MCPClient
from app.mcp.gateways import PAYMENT_SERVER, SETTLEMENT_SERVER


def main():
    for server in (PAYMENT_SERVER, SETTLEMENT_SERVER):
        client = MCPClient(server)
        print(f"\n== {server}")
        for tool in client.list_tools():
            print(f"- {tool['name']}: {tool['description'].splitlines()[0]}")
            print("  params:", list(tool["schema"].get("properties", {})))

    payments = MCPClient(PAYMENT_SERVER)
    print(
        "\nBarclays/EUR :",
        json.dumps(
            payments.call(
                "get_standing_instruction",
                {"counterparty": "Barclays", "currency": "EUR"},
            )
        ),
    )
    print(
        "Barclays/JPY :",
        payments.call(
            "get_standing_instruction",
            {"counterparty": "Barclays", "currency": "JPY"},
        ),
    )

    http = HTTPMCPClient(settings.mcp_trade_url, settings.mcp_trade_token)
    print("\n== trade server over HTTP")
    print([tool["name"] for tool in http.list_tools()])


if __name__ == "__main__":
    main()

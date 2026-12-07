from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from app.mcp import client as mcp_client
from app.mcp.client import HTTPMCPClient, MCPClient
from app.utils.errors import BusinessRuleError, ExternalServiceError
from app.utils import retry as retry_utils


def test_http_client_reuses_call_and_list_tools_interface(monkeypatch):
    transports = []
    session_calls = []

    @asynccontextmanager
    async def fake_streamablehttp_client(url, headers):
        transports.append((url, headers))
        yield object(), object(), lambda: "session-id"

    class FakeSession:
        def __init__(self, read, write):
            self.read = read
            self.write = write

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def initialize(self):
            session_calls.append("initialize")

        async def call_tool(self, tool, arguments):
            session_calls.append(("call", tool, arguments))
            return SimpleNamespace(
                isError=False,
                content=[
                    SimpleNamespace(text='{"ok": true, "data": {"status": "ok"}}')
                ],
            )

        async def list_tools(self):
            session_calls.append("list")
            return SimpleNamespace(
                tools=[
                    SimpleNamespace(
                        name="get_trade",
                        description="Read a trade",
                        inputSchema={"type": "object"},
                    )
                ]
            )

    monkeypatch.setattr(mcp_client, "streamablehttp_client", fake_streamablehttp_client)
    monkeypatch.setattr(mcp_client, "ClientSession", FakeSession)
    client = HTTPMCPClient("http://127.0.0.1:8002/mcp", "test-token")

    assert isinstance(client, MCPClient)
    assert client.call("get_trade", {"trade_id": "trade-1"}) == {"status": "ok"}
    assert client.list_tools() == [
        {
            "name": "get_trade",
            "description": "Read a trade",
            "schema": {"type": "object"},
        }
    ]
    assert transports == [
        (
            "http://127.0.0.1:8002/mcp",
            {"Authorization": "Bearer test-token"},
        ),
        (
            "http://127.0.0.1:8002/mcp",
            {"Authorization": "Bearer test-token"},
        ),
    ]
    assert session_calls == [
        "initialize",
        ("call", "get_trade", {"trade_id": "trade-1"}),
        "initialize",
        "list",
    ]


def test_http_client_maps_list_tools_transport_errors(monkeypatch):
    client = HTTPMCPClient("http://127.0.0.1:8002/mcp", "test-token")
    attempts = 0

    async def fail_list():
        nonlocal attempts
        attempts += 1
        raise RuntimeError("unauthorized")

    monkeypatch.setattr(client, "_list", fail_list)
    monkeypatch.setattr(retry_utils.time, "sleep", lambda _: None)

    with pytest.raises(ExternalServiceError, match="MCP server unavailable"):
        client.list_tools()
    assert attempts == 3


def test_http_client_retries_transport_failure_with_jitter(monkeypatch):
    client = HTTPMCPClient("http://127.0.0.1:8002/mcp", "test-token")
    attempts = 0
    delays = []

    async def fail_then_succeed(tool, arguments):
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise ConnectionError("temporary transport failure")
        return SimpleNamespace(
            isError=False,
            content=[
                SimpleNamespace(text='{"ok": true, "data": {"status": "ok"}}')
            ],
        )

    monkeypatch.setattr(client, "_call", fail_then_succeed)
    monkeypatch.setattr(retry_utils.time, "sleep", delays.append)
    monkeypatch.setattr(retry_utils.random, "random", lambda: 1.0)

    assert client.call("get_trade", {"trade_id": "trade-1"}) == {"status": "ok"}
    assert attempts == 3
    assert delays == [0.5, 1.0]


def test_http_client_does_not_retry_business_tool_errors(monkeypatch):
    client = HTTPMCPClient("http://127.0.0.1:8002/mcp", "test-token")
    attempts = 0

    async def business_error(tool, arguments):
        nonlocal attempts
        attempts += 1
        return SimpleNamespace(
            isError=False,
            content=[
                SimpleNamespace(
                    text=(
                        '{"ok": false, "error": {'
                        '"code": "business_rule_violation", '
                        '"message": "invalid state"}}'
                    )
                )
            ],
        )

    monkeypatch.setattr(client, "_call", business_error)
    monkeypatch.setattr(retry_utils.time, "sleep", lambda _: None)

    with pytest.raises(BusinessRuleError, match="invalid state"):
        client.call("create_payment", {})
    assert attempts == 1

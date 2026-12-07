from types import SimpleNamespace

import pytest

from app.mcp.client import MCPClient
from app.utils.errors import ExternalServiceError
from app.utils.retry import backoff_delay, retry_call


def test_backoff_delay_uses_full_jitter_and_cap():
    assert backoff_delay(1, base=2, cap=10, rng=lambda: 0.5) == 1
    assert backoff_delay(5, base=2, cap=10, rng=lambda: 1) == 10


def test_retry_call_retries_and_returns_result():
    calls = 0
    delays = []

    def operation():
        nonlocal calls
        calls += 1
        if calls < 3:
            raise ConnectionError("temporary")
        return "ok"

    result = retry_call(
        operation,
        attempts=3,
        base_delay=0.25,
        max_delay=1,
        sleep=delays.append,
        rng=lambda: 1,
    )

    assert result == "ok"
    assert calls == 3
    assert delays == [0.25, 0.5]


def test_retry_call_reraises_after_attempt_limit():
    calls = 0

    def operation():
        nonlocal calls
        calls += 1
        raise ConnectionError("temporary")

    with pytest.raises(ConnectionError, match="temporary"):
        retry_call(operation, attempts=2, sleep=lambda _: None, rng=lambda: 0)

    assert calls == 2


def test_retry_call_does_not_retry_unconfigured_exception():
    calls = 0

    def operation():
        nonlocal calls
        calls += 1
        raise ValueError("invalid input")

    with pytest.raises(ValueError, match="invalid input"):
        retry_call(
            operation,
            attempts=3,
            retry_on=(ConnectionError,),
            sleep=lambda _: None,
        )

    assert calls == 1


def test_mcp_client_retries_transport(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda _: None)
    client = MCPClient("x")
    calls = []
    result = SimpleNamespace(
        isError=False,
        content=[SimpleNamespace(text='{"ok": true, "data": {"a": 1}}')],
    )

    def flaky(tool, arguments):
        calls.append(1)
        if len(calls) < 3:
            raise ConnectionError("temporary")
        return result

    monkeypatch.setattr(client, "_transport", flaky)

    assert client.call("t", {}) == {"a": 1}
    assert len(calls) == 3


def test_mcp_client_wraps_exhausted_transport_retries(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda _: None)
    client = MCPClient("x")

    def fail(tool, arguments):
        raise ConnectionError("temporary")

    monkeypatch.setattr(client, "_transport", fail)

    with pytest.raises(ExternalServiceError):
        client.call("t", {})

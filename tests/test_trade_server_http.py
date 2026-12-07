import pytest

from app.config.settings import settings
from app.mcp.auth import BearerAuthMiddleware
from app.mcp.servers import trade_server_http


def test_http_trade_server_requires_minimum_token_length(monkeypatch):
    monkeypatch.setattr(settings, "mcp_trade_token", "short")

    with pytest.raises(RuntimeError, match="at least 24 characters"):
        trade_server_http.build_app()


def test_http_trade_server_wraps_streamable_app_with_bearer_auth(monkeypatch):
    token = "t" * 24
    app = object()
    monkeypatch.setattr(settings, "mcp_trade_token", token)
    monkeypatch.setattr(trade_server_http.mcp, "streamable_http_app", lambda: app)

    wrapped = trade_server_http.build_app()

    assert isinstance(wrapped, BearerAuthMiddleware)
    assert wrapped.app is app
    assert wrapped.token == token.encode()

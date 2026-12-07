import pytest
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from app.mcp.auth import BearerAuthMiddleware

TOKEN = "a-test-token-with-enough-length-123"


@pytest.fixture
def http():
    inner = Starlette(routes=[Route("/mcp", lambda request: PlainTextResponse("tools"))])
    return TestClient(BearerAuthMiddleware(inner, TOKEN))


def test_missing_token_rejected(http):
    response = http.get("/mcp")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_wrong_token_rejected(http):
    response = http.get("/mcp", headers={"Authorization": "Bearer nope"})

    assert response.status_code == 401


def test_wrong_scheme_rejected(http):
    response = http.get("/mcp", headers={"Authorization": f"Basic {TOKEN}"})

    assert response.status_code == 401


def test_correct_token_passes_through(http):
    response = http.get("/mcp", headers={"Authorization": f"Bearer {TOKEN}"})

    assert response.status_code == 200
    assert response.text == "tools"


def test_empty_configured_token_rejected():
    inner = Starlette(routes=[Route("/mcp", lambda request: PlainTextResponse("tools"))])
    client = TestClient(BearerAuthMiddleware(inner, ""))

    response = client.get("/mcp", headers={"Authorization": "Bearer "})

    assert response.status_code == 401

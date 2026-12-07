import json
import logging
import re
from io import StringIO

from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from app.utils.correlation import (
    CorrelationIdMiddleware,
    correlation_scope,
    get_correlation_id,
)
from app.utils.logging import JsonFormatter


def test_safe_incoming_id_is_echoed_and_added_to_logs():
    correlation_id = "trace_123-abc"
    output = StringIO()
    handler = logging.StreamHandler(output)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("test.correlation")
    previous_level = logger.level
    previous_propagate = logger.propagate
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    async def endpoint(_request):
        logger.info("request handled")
        return PlainTextResponse(get_correlation_id())

    app = Starlette(routes=[Route("/", endpoint)])
    client = TestClient(CorrelationIdMiddleware(app))
    try:
        response = client.get("/", headers={"X-Correlation-ID": correlation_id})
    finally:
        logger.removeHandler(handler)
        handler.close()
        logger.setLevel(previous_level)
        logger.propagate = previous_propagate

    log_entry = json.loads(output.getvalue())
    assert response.headers["x-correlation-id"] == correlation_id
    assert response.text == correlation_id
    assert log_entry["correlation_id"] == correlation_id


def test_missing_or_unsafe_id_is_replaced_with_safe_id():
    async def endpoint(_request):
        return PlainTextResponse(get_correlation_id())

    client = TestClient(
        CorrelationIdMiddleware(Starlette(routes=[Route("/", endpoint)]))
    )

    for headers in ({}, {"X-Correlation-ID": "unsafe id"}):
        response = client.get("/", headers=headers)
        correlation_id = response.headers["x-correlation-id"]

        assert re.fullmatch(r"[A-Za-z0-9_-]{8,64}", correlation_id)
        assert correlation_id != headers.get("X-Correlation-ID")
        assert response.text == correlation_id


def test_fastapi_app_returns_correlation_header(client):
    correlation_id = "request_1234"

    response = client.get(
        "/health",
        headers={"X-Correlation-ID": correlation_id},
    )

    assert response.headers["x-correlation-id"] == correlation_id


def test_correlation_scope_generates_and_restores_job_id():
    with correlation_scope("request-1234"):
        with correlation_scope() as job_id:
            assert re.fullmatch(r"job-[0-9a-f]{12}", job_id)
            assert get_correlation_id() == job_id
        assert get_correlation_id() == "request-1234"

    assert get_correlation_id() == "-"

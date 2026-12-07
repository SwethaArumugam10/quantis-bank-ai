import re
import uuid
from contextlib import contextmanager
from collections.abc import Iterator
from contextvars import ContextVar

_correlation_id: ContextVar[str] = ContextVar("correlation_id", default="-")
_SAFE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def get_correlation_id() -> str:
    return _correlation_id.get()


@contextmanager
def correlation_scope(cid: str | None = None) -> Iterator[str]:
    """Gives a background job its own correlation ID, like a request gets."""
    token = _correlation_id.set(cid or f"job-{uuid.uuid4().hex[:12]}")
    try:
        yield get_correlation_id()
    finally:
        _correlation_id.reset(token)


@contextmanager
def correlation_id_context(correlation_id: str | None = None) -> Iterator[str]:
    value = correlation_id or uuid.uuid4().hex
    if not _SAFE.fullmatch(value):
        raise ValueError("Invalid correlation ID")
    token = _correlation_id.set(value)
    try:
        yield value
    finally:
        _correlation_id.reset(token)


class CorrelationIdMiddleware:
    """Pure ASGI middleware; accepts only safe incoming correlation IDs."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = (
            dict(scope["headers"])
            .get(b"x-correlation-id", b"")
            .decode("latin-1")
        )
        correlation_id = (
            incoming if _SAFE.match(incoming) else uuid.uuid4().hex
        )
        token = _correlation_id.set(correlation_id)

        async def send_with_header(message):
            if message["type"] == "http.response.start":
                message["headers"] = list(message.get("headers", [])) + [
                    (b"x-correlation-id", correlation_id.encode())
                ]
            await send(message)

        try:
            await self.app(scope, receive, send_with_header)
        finally:
            _correlation_id.reset(token)

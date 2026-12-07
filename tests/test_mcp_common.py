import json

from app.mcp import common
from app.utils.errors import NotFoundError


class FakeSession:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False


def test_run_tool_returns_success_envelope(monkeypatch):
    monkeypatch.setattr(common, "SessionLocal", FakeSession)

    result = json.loads(common.run_tool(lambda db: {"result": "ok"}))

    assert result == {"ok": True, "data": {"result": "ok"}}


def test_run_tool_returns_app_error_envelope(monkeypatch):
    monkeypatch.setattr(common, "SessionLocal", FakeSession)

    def fail(db):
        raise NotFoundError("record missing")

    result = json.loads(common.run_tool(fail))

    assert result == {
        "ok": False,
        "error": {"code": "not_found", "message": "record missing"},
    }


def test_run_tool_logs_unexpected_error_and_returns_generic_envelope(
    monkeypatch, caplog
):
    monkeypatch.setattr(common, "SessionLocal", FakeSession)

    def fail(db):
        raise RuntimeError("sensitive internal details")

    with caplog.at_level("ERROR", logger=common.__name__):
        result = json.loads(common.run_tool(fail))

    assert result == {
        "ok": False,
        "error": {"code": "internal_error", "message": "Tool failed"},
    }
    assert "tool crashed" in caplog.text
    assert "sensitive internal details" in caplog.text

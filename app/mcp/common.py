import json
import logging
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.utils.errors import AppError

logger = logging.getLogger(__name__)


def run_tool(fn: Callable[[Session], dict | None]) -> str:
    """Run one tool call in its own DB session and return a JSON envelope.

    Success: {"ok": true, "data": ...}
    Failure: {"ok": false, "error": {"code": ..., "message": ...}}
    """
    try:
        with SessionLocal() as db:
            return json.dumps({"ok": True, "data": fn(db)})
    except AppError as exc:
        return json.dumps(
            {"ok": False, "error": {"code": exc.code, "message": exc.message}}
        )
    except Exception:
        logger.exception("tool crashed")
        return json.dumps(
            {
                "ok": False,
                "error": {"code": "internal_error", "message": "Tool failed"},
            }
        )

import logging
import uuid
from collections.abc import Callable
from datetime import date, datetime, time, timezone
from sqlalchemy.orm import Session
from app.agents.ports import SettlementGateway
from app.agents.rules import Check
from app.services.trade_service import TradeService

logger = logging.getLogger(__name__)

CUTOFF = time(16, 0)   # 16:00 UTC, from the failed-settlement procedure

class SettlementAgent:
    def __init__(self, db: Session, gateway: SettlementGateway,
                 now: Callable[[], datetime] | None = None):
        self.trades = TradeService(db)
        self.gateway = gateway
        self.now = now or (lambda: datetime.now(timezone.utc))   # injectable clock for tests

    def _overdue(self, expected_iso: str) -> bool:
        cutoff = datetime.combine(date.fromisoformat(expected_iso), CUTOFF, tzinfo=timezone.utc)
        return self.now() >= cutoff

    def run(self, state: dict) -> dict:
        trade_id = state["trade_id"]
        s = self.gateway.ensure_settlement(trade_id, state["trade"]["settlement_date"])
        if s["status"] == "PENDING" and self._overdue(s["expected_date"]):
            s = self.gateway.fail(trade_id, "No settlement confirmation received by the 16:00 UTC cutoff")

        base = {"stage": "settlement", "explanation": ""}
        if s["status"] == "SETTLED":
            self.trades.transition(
                uuid.UUID(trade_id),
                "SETTLED",
                actor="agent:settlement",
            )
            return {**base, "trade_status": "SETTLED", "outcome": "SETTLED",
                    "events": ["settlement confirmed"]}
        if s["status"] == "FAILED":
            check = Check("settlement_confirmation", "fail", s["failure_reason"] or "Settlement failed")
            return {**base, "checks": [check.to_dict()], "events": ["settlement failed"]}
        return {**base, "outcome": "MONITORING_SETTLEMENT",
                "events": [f"settlement pending, expected {s['expected_date']}"]}
import logging
import time
import uuid

from sqlalchemy.orm import Session, sessionmaker

from app.config.settings import settings
from app.models.ops_schemas import WorkflowResult
from app.services.audit_service import AuditService
from app.services.lock_service import RunLockService
from app.services.trade_service import TradeService
from app.utils.errors import RunInProgressError

logger = logging.getLogger(__name__)

WORKER_ACTOR = "worker"


class WorkflowService:
    def __init__(
        self,
        db: Session,
        graph,
        locks: RunLockService | None = None,
        gate=None,
    ):
        self.db = db
        self.trades = TradeService(db)
        self.graph = graph
        self.locks = locks or RunLockService(sessionmaker(bind=db.get_bind()))
        self.gate = gate

    def run(self, trade_id: uuid.UUID, user: str) -> WorkflowResult:
        self.trades.get(trade_id)
        trade_key = str(trade_id)
        owner = uuid.uuid4().hex
        if not self.locks.acquire(
            trade_key,
            owner,
            settings.run_lock_ttl_seconds,
        ):
            raise RunInProgressError(
                "A workflow run for this trade is already in progress"
            )

        try:
            started = time.perf_counter()
            result = self.graph.invoke({"trade_id": trade_key})
            outcome = result.get("outcome")
            logger.info(
                "workflow run trade=%s user=%s outcome=%s ms=%d",
                trade_id,
                user,
                outcome,
                (time.perf_counter() - started) * 1000,
            )
            if not (user == WORKER_ACTOR and outcome == "MONITORING_SETTLEMENT"):
                AuditService.record(
                    self.db,
                    "workflow.run",
                    "trade",
                    trade_key,
                    actor=user,
                    details={"status": outcome} if outcome is not None else None,
                )
                self.db.commit()
            if outcome == "AWAITING_APPROVAL" and self.gate:
                try:
                    self.gate.start(trade_id)
                except Exception:
                    self.db.rollback()
                    logger.warning(
                        "approval gate start failed trade=%s",
                        trade_id,
                        exc_info=True,
                    )
        except Exception:
            self.db.rollback()
            raise
        finally:
            self.locks.release(trade_key, owner)

        return WorkflowResult(
            trade_id=trade_id,
            outcome=outcome,
            trade_status=result.get("trade_status"),
            exception_id=result.get("exception_id"),
            events=result.get("events", []),
            issues=[
                check
                for check in result.get("checks", [])
                if check["status"] != "pass"
            ],
            explanation=result.get("explanation") or None,
        )

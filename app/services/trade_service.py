import logging
import uuid
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.db.repositories.trade_repository import TradeRepository
from app.models.trade import Trade
from app.models.schemas import TradeCreate, TradeUpdate
from app.utils.errors import NotFoundError, ConflictError, BusinessRuleError

from app.models.schemas import Decision, DecisionRequest
from app.models.user import User
from app.utils.errors import ForbiddenError

logger = logging.getLogger(__name__)

EDITABLE = {"PENDING_VERIFICATION"}
CANCELLABLE = {"PENDING_VERIFICATION", "VERIFIED", "PENDING_APPROVAL"}

class TradeService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = TradeRepository(db)

    def create(self, data: TradeCreate, user: str = "system") -> Trade:
        ref = f"TRD-{datetime.now(timezone.utc):%Y%m%d}-{uuid.uuid4().hex[:8].upper()}"
        trade = Trade(trade_ref=ref, created_by=user, **data.model_dump(mode="python"))
        trade.trade_type = data.trade_type.value
        self.repo.add(trade)
        self.db.commit()
        logger.info("trade created ref=%s type=%s", trade.trade_ref, trade.trade_type)
        return trade

    def get(self, trade_id: uuid.UUID) -> Trade:
        trade = self.repo.get(trade_id)
        if not trade:
            raise NotFoundError(f"Trade {trade_id} not found")
        return trade

    def list(self, status: str | None, limit: int, offset: int) -> list[Trade]:
        return self.repo.list(status, limit, offset)

    def update(self, trade_id: uuid.UUID, data: TradeUpdate) -> Trade:
        trade = self.get(trade_id)
        if trade.status not in EDITABLE:
            raise ConflictError(f"Trade in status {trade.status} cannot be edited")
        changes = data.model_dump(exclude_unset=True)
        new_settlement = changes.get("settlement_date", trade.settlement_date)
        if new_settlement < trade.trade_date:
            raise BusinessRuleError("settlement_date cannot be before trade_date")
        for field, value in changes.items():
            setattr(trade, field, value)
        self.db.commit()
        logger.info("trade updated ref=%s fields=%s", trade.trade_ref, list(changes))
        return trade

    def cancel(self, trade_id: uuid.UUID) -> Trade:
        trade = self.get(trade_id)
        if trade.status not in CANCELLABLE:
            raise ConflictError(f"Trade in status {trade.status} cannot be cancelled")
        trade.status = "CANCELLED"
        self.db.commit()
        logger.info("trade cancelled ref=%s", trade.trade_ref)
        return trade




    def decide(self, trade_id: uuid.UUID, body: DecisionRequest, approver: User) -> Trade:
        trade = self.get(trade_id)
        if trade.status != "PENDING_APPROVAL":
            raise ConflictError(f"Trade in status {trade.status} is not awaiting approval")
        if trade.created_by == approver.username:
            logger.warning("maker-checker violation ref=%s user=%s", trade.trade_ref, approver.username)
            raise ForbiddenError("The person who created a trade cannot approve it")
        trade.status = "APPROVED" if body.decision == Decision.APPROVE else "REJECTED"
        self.db.commit()
        logger.info(
            "trade decision ref=%s decision=%s by=%s comment=%s",
            trade.trade_ref, body.decision.value, approver.username, body.comment,
        )
        return trade

    def apply_verification(self, trade_id: uuid.UUID, new_status: str) -> Trade:
        trade = self.get(trade_id)
        if trade.status != "PENDING_VERIFICATION":
            raise ConflictError(f"Trade in status {trade.status} is not awaiting verification")
        trade.status = new_status
        self.db.commit()
        logger.info("trade verified ref=%s status=%s", trade.trade_ref, new_status)
        return trade
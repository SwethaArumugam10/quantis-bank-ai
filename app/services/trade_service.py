import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.repositories.trade_repository import TradeRepository
from app.models.operations import Approval
from app.models.schemas import Decision, DecisionRequest, TradeCreate, TradeUpdate
from app.models.trade import Trade
from app.models.user import User
from app.services.audit_service import AuditService
from app.utils.errors import (
    BusinessRuleError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)

logger = logging.getLogger(__name__)

EDITABLE = {"PENDING_VERIFICATION"}
CANCELLABLE = {"PENDING_VERIFICATION", "VERIFIED", "PENDING_APPROVAL"}
TRANSITIONS = {
    "PENDING_VERIFICATION": {
        "VERIFIED",
        "PENDING_APPROVAL",
        "EXCEPTION",
        "CANCELLED",
    },
    "VERIFIED": {"PAYMENT_VALIDATED", "EXCEPTION", "CANCELLED"},
    "PENDING_APPROVAL": {"APPROVED", "REJECTED", "EXCEPTION", "CANCELLED"},
    "APPROVED": {"PAYMENT_VALIDATED", "EXCEPTION"},
    "PAYMENT_VALIDATED": {"SETTLED", "EXCEPTION"},
    "EXCEPTION": {"PENDING_VERIFICATION", "CANCELLED"},
}


class TradeService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = TradeRepository(db)

    def _open_approval(self, trade: Trade) -> Approval:
        approval = Approval(trade_id=trade.id, requested_by=trade.created_by)
        self.db.add(approval)
        return approval

    def _withdraw_approvals(self, trade_id: uuid.UUID) -> None:
        pending = self.db.scalars(
            select(Approval).where(
                Approval.trade_id == trade_id,
                Approval.status == "PENDING",
            )
        )
        for approval in pending:
            approval.status = "WITHDRAWN"

    def validate_approval_actor(self, trade: Trade, approver: User) -> None:
        if trade.created_by == approver.username:
            AuditService.record(
                self.db,
                "approval.denied_maker_checker",
                "trade",
                str(trade.id),
                actor=approver.username,
                details={"reason": "maker_checker_violation"},
            )
            self.db.commit()
            logger.warning(
                "maker-checker violation ref=%s user=%s",
                trade.trade_ref,
                approver.username,
            )
            raise ForbiddenError("The person who created a trade cannot approve it")

    def create(self, data: TradeCreate, user: str = "system") -> Trade:
        ref = f"TRD-{datetime.now(timezone.utc):%Y%m%d}-{uuid.uuid4().hex[:8].upper()}"
        trade = Trade(
            trade_ref=ref,
            created_by=user,
            **data.model_dump(mode="python"),
        )
        trade.trade_type = data.trade_type.value
        self.repo.add(trade)
        AuditService.record(
            self.db,
            "trade.created",
            "trade",
            str(trade.id),
            actor=user,
            to_status=trade.status,
            details={"reason": "trade_created"},
        )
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

    def update(
        self,
        trade_id: uuid.UUID,
        data: TradeUpdate,
        user: str = "system",
    ) -> Trade:
        trade = self.get(trade_id)
        if trade.status not in EDITABLE:
            raise ConflictError(f"Trade in status {trade.status} cannot be edited")
        changes = data.model_dump(exclude_unset=True)
        new_settlement = changes.get("settlement_date", trade.settlement_date)
        if new_settlement is None:
            raise BusinessRuleError("settlement_date is required")
        if new_settlement < trade.trade_date:
            raise BusinessRuleError("settlement_date cannot be before trade_date")
        for field, value in changes.items():
            setattr(trade, field, value)
        AuditService.record(
            self.db,
            "trade.updated",
            "trade",
            str(trade.id),
            actor=user,
            details={"reason": "trade_fields_updated"},
        )
        self.db.commit()
        logger.info("trade updated ref=%s fields=%s", trade.trade_ref, list(changes))
        return trade

    def cancel(self, trade_id: uuid.UUID, user: str = "system") -> Trade:
        trade = self.get(trade_id)
        if trade.status not in CANCELLABLE:
            raise ConflictError(f"Trade in status {trade.status} cannot be cancelled")
        old = trade.status
        trade.status = "CANCELLED"
        self._withdraw_approvals(trade.id)
        AuditService.record(
            self.db,
            "trade.cancelled",
            "trade",
            str(trade.id),
            actor=user,
            from_status=old,
            to_status="CANCELLED",
        )
        self.db.commit()
        logger.info("trade cancelled ref=%s", trade.trade_ref)
        return trade

    def apply_verification(self, trade_id: uuid.UUID, new_status: str) -> Trade:
        trade = self.get(trade_id)
        if trade.status != "PENDING_VERIFICATION":
            raise ConflictError(
                f"Trade in status {trade.status} is not awaiting verification"
            )
        old = trade.status
        trade.status = new_status
        if new_status == "PENDING_APPROVAL":
            self._open_approval(trade)
        AuditService.record(
            self.db,
            "trade.verified",
            "trade",
            str(trade.id),
            actor="agent:verification",
            from_status=old,
            to_status=new_status,
        )
        self.db.commit()
        logger.info("trade verified ref=%s status=%s", trade.trade_ref, new_status)
        return trade

    def transition(
        self,
        trade_id: uuid.UUID,
        new_status: str,
        commit: bool = True,
        actor: str = "agent:workflow",
    ) -> Trade:
        trade = self.get(trade_id)
        if new_status not in TRANSITIONS.get(trade.status, set()):
            raise ConflictError(
                f"Illegal status transition {trade.status} -> {new_status}"
            )
        old = trade.status
        trade.status = new_status
        if new_status in ("EXCEPTION", "CANCELLED"):
            self._withdraw_approvals(trade.id)
        AuditService.record(
            self.db,
            "trade.transition",
            "trade",
            str(trade.id),
            actor=actor,
            from_status=old,
            to_status=new_status,
        )
        if commit:
            self.db.commit()
        else:
            self.db.flush()
        logger.info(
            "trade transition ref=%s %s -> %s",
            trade.trade_ref,
            old,
            new_status,
        )
        return trade

    def decide(
        self,
        trade_id: uuid.UUID,
        body: DecisionRequest,
        approver: User,
    ) -> Trade:
        trade = self.db.scalar(
            select(Trade)
            .where(Trade.id == trade_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if not trade:
            raise NotFoundError(f"Trade {trade_id} not found")
        if trade.status != "PENDING_APPROVAL":
            raise ConflictError(
                f"Trade in status {trade.status} is not awaiting approval"
            )

        self.validate_approval_actor(trade, approver)

        approval = self.db.scalar(
            select(Approval).where(
                Approval.trade_id == trade.id,
                Approval.status == "PENDING",
            )
        )
        if approval is None:
            approval = self._open_approval(trade)
            self.db.flush()

        old = trade.status
        new = "APPROVED" if body.decision == Decision.APPROVE else "REJECTED"
        trade.status = new
        approval.status = new
        approval.decided_by = approver.username
        approval.decision_comment = body.comment
        approval.decided_at = datetime.now(timezone.utc)
        AuditService.record(
            self.db,
            f"approval.{new.lower()}",
            "trade",
            str(trade.id),
            actor=approver.username,
            from_status=old,
            to_status=new,
            details={"approval_id": approval.id, "status": new},
        )
        self.db.commit()
        logger.info(
            "trade decision ref=%s decision=%s by=%s",
            trade.trade_ref,
            new,
            approver.username,
        )
        return trade

    def list_approvals(
        self,
        status: str | None,
        limit: int,
        offset: int,
    ) -> list[Approval]:
        statement = select(Approval).order_by(Approval.requested_at.desc())
        if status:
            statement = statement.where(Approval.status == status)
        return list(self.db.scalars(statement.limit(limit).offset(offset)))

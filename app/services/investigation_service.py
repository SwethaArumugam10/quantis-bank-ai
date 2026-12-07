import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.operations import ExceptionRecord, Payment, Settlement
from app.services.trade_service import TradeService
from app.utils.errors import BusinessRuleError


def _uid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise BusinessRuleError("trade_id must be a UUID") from exc


class InvestigationService:
    """Read-only views for investigators. Nothing in this class changes data."""

    def __init__(self, db: Session):
        self.db = db
        self.trades = TradeService(db)

    def get_trade(self, trade_id: str) -> dict:
        trade = self.trades.get(_uid(trade_id))
        return {
            "trade_ref": trade.trade_ref,
            "status": trade.status,
            "trade_type": trade.trade_type,
            "counterparty": trade.counterparty,
            "currency": trade.currency,
            "notional": str(trade.notional),
            "trade_date": trade.trade_date.isoformat(),
            "settlement_date": trade.settlement_date.isoformat(),
            "created_by": trade.created_by,
        }

    def get_trade_payment(self, trade_id: str) -> dict | None:
        payment = self.db.scalar(
            select(Payment).where(Payment.trade_id == _uid(trade_id))
        )
        if not payment:
            return None
        return {
            "payment_ref": payment.payment_ref,
            "status": payment.status,
            "currency": payment.currency,
            "amount": str(payment.amount),
            "value_date": payment.value_date.isoformat(),
            "beneficiary_account": "****" + payment.beneficiary_account[-4:],
            "reject_reason": payment.reject_reason,
        }

    def get_trade_settlement(self, trade_id: str) -> dict | None:
        settlement = self.db.scalar(
            select(Settlement).where(Settlement.trade_id == _uid(trade_id))
        )
        if not settlement:
            return None
        return {
            "status": settlement.status,
            "expected_date": settlement.expected_date.isoformat(),
            "failure_reason": settlement.failure_reason,
            "confirmed_at": (
                settlement.confirmed_at.isoformat()
                if settlement.confirmed_at
                else None
            ),
        }

    def get_exception_history(self, trade_id: str) -> list[dict]:
        rows = self.db.scalars(
            select(ExceptionRecord)
            .where(ExceptionRecord.trade_id == _uid(trade_id))
            .order_by(ExceptionRecord.created_at.desc())
            .limit(10)
        )
        return [
            {
                "stage": record.stage,
                "category": record.category,
                "severity": record.severity,
                "status": record.status,
                "detail": record.detail,
                "created_at": record.created_at.isoformat(),
            }
            for record in rows
        ]

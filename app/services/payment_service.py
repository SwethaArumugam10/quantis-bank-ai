import logging
import uuid
from datetime import date
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.models.operations import Payment, StandingInstruction
from app.utils.errors import BusinessRuleError, NotFoundError

logger = logging.getLogger(__name__)

def _ssi_dict(s: StandingInstruction) -> dict:
    return {"counterparty": s.counterparty, "currency": s.currency,
            "account_number": s.account_number, "bank_bic": s.bank_bic, "is_active": s.is_active}

def _payment_dict(p: Payment) -> dict:
    return {"payment_ref": p.payment_ref, "trade_id": str(p.trade_id), "currency": p.currency,
            "amount": str(p.amount), "beneficiary": p.beneficiary,
            "beneficiary_account": p.beneficiary_account, "value_date": p.value_date.isoformat(),
            "status": p.status, "reject_reason": p.reject_reason}

class PaymentService:
    """Plays the role of the bank's payment system. Returns JSON-safe dicts, like an MCP tool would."""

    def __init__(self, db: Session):
        self.db = db

    def get_standing_instruction(self, counterparty: str, currency: str) -> dict | None:
        ssi = self.db.scalar(select(StandingInstruction).where(
            StandingInstruction.counterparty == counterparty, StandingInstruction.currency == currency))
        return _ssi_dict(ssi) if ssi else None

    def _find(self, trade_id: uuid.UUID) -> Payment | None:
        return self.db.scalar(select(Payment).where(Payment.trade_id == trade_id))

    def view(self, trade_id: uuid.UUID) -> Payment:
        payment = self._find(trade_id)
        if not payment:
            raise NotFoundError("No payment exists for this trade")
        return payment

    def create_payment(self, trade: dict) -> dict:
        """Idempotent: one payment per trade. A REJECTED payment is amended in place."""
        trade_id = uuid.UUID(trade["trade_id"])
        existing = self._find(trade_id)
        if existing and existing.status != "REJECTED":
            return _payment_dict(existing)

        ssi = self.db.scalar(select(StandingInstruction).where(
            StandingInstruction.counterparty == trade["counterparty"],
            StandingInstruction.currency == trade["currency"],
            StandingInstruction.is_active.is_(True)))
        if not ssi:
            raise BusinessRuleError("No active standing instruction for this counterparty and currency")

        if existing:   # retry after a rejection: refresh from current trade and SSI data
            existing.currency = trade["currency"]
            existing.amount = Decimal(trade["notional"])
            existing.beneficiary = trade["counterparty"]
            existing.beneficiary_account = ssi.account_number
            existing.value_date = date.fromisoformat(trade["settlement_date"])
            existing.status, existing.reject_reason = "INSTRUCTED", None
            self.db.commit()
            logger.info("payment amended ref=%s trade=%s", existing.payment_ref, trade["trade_ref"])
            return _payment_dict(existing)

        payment = Payment(
            payment_ref=f"PAY-{uuid.uuid4().hex[:10].upper()}", trade_id=trade_id,
            currency=trade["currency"], amount=Decimal(trade["notional"]),
            beneficiary=trade["counterparty"], beneficiary_account=ssi.account_number,
            value_date=date.fromisoformat(trade["settlement_date"]),
        )
        self.db.add(payment)
        try:
            self.db.commit()
        except IntegrityError:          # a concurrent run won the race: use its row
            self.db.rollback()
            existing = self._find(trade_id)
            if existing:
                return _payment_dict(existing)
            raise
        logger.info("payment instructed ref=%s trade=%s", payment.payment_ref, trade["trade_ref"])
        return _payment_dict(payment)

    def set_status(self, payment_ref: str, status: str, reason: str | None = None) -> dict:
        payment = self.db.scalar(select(Payment).where(Payment.payment_ref == payment_ref))
        if not payment:
            raise NotFoundError(f"Payment {payment_ref} not found")
        payment.status = status
        payment.reject_reason = reason[:255] if reason else None
        self.db.commit()
        logger.info("payment status ref=%s status=%s", payment_ref, status)
        return _payment_dict(payment)
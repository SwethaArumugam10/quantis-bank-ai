import logging
import uuid
from sqlalchemy.orm import Session
from app.agents.payment_rules import check_instruction, check_standing_instruction
from app.agents.ports import PaymentGateway
from app.services.trade_service import TradeService

logger = logging.getLogger(__name__)

class PaymentAgent:
    def __init__(self, db: Session, gateway: PaymentGateway):
        self.trades = TradeService(db)
        self.gateway = gateway

    def run(self, state: dict) -> dict:
        trade = state["trade"]
        ssi = self.gateway.get_standing_instruction(trade["counterparty"], trade["currency"])
        checks = check_standing_instruction(ssi)

        payment = None
        if all(c.status == "pass" for c in checks):
            payment = self.gateway.create_payment(trade)       # idempotent
            checks += check_instruction(trade, ssi, payment)

        ok = all(c.status == "pass" for c in checks)
        failures = "; ".join(c.detail for c in checks if c.status == "fail")
        if payment:
            self.gateway.set_status(payment["payment_ref"], "VALIDATED" if ok else "REJECTED",
                                    None if ok else failures)

        update = {"stage": "payment", "explanation": "", "checks": [c.to_dict() for c in checks]}
        if ok:
            self.trades.transition(
                uuid.UUID(state["trade_id"]),
                "PAYMENT_VALIDATED",
                actor="agent:payment",
            )
            update.update(trade_status="PAYMENT_VALIDATED", events=["payment validated"])
        else:
            update["events"] = [f"payment validation failed: {failures}"]
        return update
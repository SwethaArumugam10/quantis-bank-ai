import logging
import uuid
from collections.abc import Callable
from datetime import datetime
from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session
from app.agents.exception_agent import ExceptionAgent
from app.agents.payment_agent import PaymentAgent
from app.agents.ports import PaymentGateway, SettlementGateway
from app.agents.settlement_agent import SettlementAgent
from app.agents.state import WorkflowState, snapshot_trade
from app.agents.trade_agent import TradeVerificationAgent
from app.rag.llm import NovaClient
from app.rag.retriever import Retriever
from app.services.trade_service import TradeService

logger = logging.getLogger(__name__)

ENTRY_ROUTES = {
    "PENDING_VERIFICATION": "verify_trade",
    "VERIFIED": "validate_payment",
    "APPROVED": "validate_payment",
    "PAYMENT_VALIDATED": "track_settlement",
}
IDLE_OUTCOMES = {
    "PENDING_APPROVAL": "AWAITING_APPROVAL",
    "EXCEPTION": "EXCEPTION_OPEN",
    "SETTLED": "SETTLED",
}

class TradeWorkflow:
    def __init__(self, db: Session, retriever: Retriever, llm: NovaClient,
                 payments: PaymentGateway, settlements: SettlementGateway,
                 now: Callable[[], datetime] | None = None, investigator=None):
        self.trades = TradeService(db)
        self.verifier = TradeVerificationAgent(db, retriever, llm).build()   # Part A graph
        self.payment_agent = PaymentAgent(db, payments)
        self.settlement_agent = SettlementAgent(db, settlements, now)
        self.exception_agent = ExceptionAgent(db, retriever, llm, investigator)

    # ---- nodes ----
    def load_trade(self, state: WorkflowState) -> dict:
        trade = self.trades.get(uuid.UUID(state["trade_id"]))
        return {"trade": snapshot_trade(trade), "trade_status": trade.status,
                "events": [f"loaded status={trade.status}"]}

    def verify_trade(self, state: WorkflowState) -> dict:
        result = self.verifier.invoke({"trade_id": state["trade_id"]})
        return {"stage": "verification", "trade_status": result["new_status"],
                "checks": result["checks"], "explanation": result.get("explanation") or "",
                "events": [f"verification -> {result['new_status']}"]}

    def validate_payment(self, state: WorkflowState) -> dict:
        return self.payment_agent.run(state)

    def track_settlement(self, state: WorkflowState) -> dict:
        return self.settlement_agent.run(state)

    def handle_exception(self, state: WorkflowState) -> dict:
        return self.exception_agent.run(state)

    def finish(self, state: WorkflowState) -> dict:
        outcome = state.get("outcome") or IDLE_OUTCOMES.get(state["trade_status"], "NOT_ACTIONABLE")
        logger.info("workflow finished trade=%s outcome=%s", state["trade"]["trade_ref"], outcome)
        return {"outcome": outcome, "events": [f"finished outcome={outcome}"]}

    # ---- routing: plain functions over state, no LLM involved ----
    @staticmethod
    def route_entry(state: WorkflowState) -> str:
        return ENTRY_ROUTES.get(state["trade_status"], "finish")

    @staticmethod
    def route_after_verify(state: WorkflowState) -> str:
        return {"VERIFIED": "validate_payment", "EXCEPTION": "handle_exception"}.get(
            state["trade_status"], "finish")

    @staticmethod
    def route_after_payment(state: WorkflowState) -> str:
        return "track_settlement" if state["trade_status"] == "PAYMENT_VALIDATED" else "handle_exception"

    @staticmethod
    def route_after_settlement(state: WorkflowState) -> str:
        return "finish" if state.get("outcome") else "handle_exception"

    def build(self):
        g = StateGraph(WorkflowState)
        for name in ("load_trade", "verify_trade", "validate_payment",
                     "track_settlement", "handle_exception", "finish"):
            g.add_node(name, getattr(self, name))

        g.add_edge(START, "load_trade")
        g.add_conditional_edges("load_trade", self.route_entry, {
            "verify_trade": "verify_trade", "validate_payment": "validate_payment",
            "track_settlement": "track_settlement", "finish": "finish"})
        g.add_conditional_edges("verify_trade", self.route_after_verify, {
            "validate_payment": "validate_payment", "handle_exception": "handle_exception",
            "finish": "finish"})
        g.add_conditional_edges("validate_payment", self.route_after_payment, {
            "track_settlement": "track_settlement", "handle_exception": "handle_exception"})
        g.add_conditional_edges("track_settlement", self.route_after_settlement, {
            "finish": "finish", "handle_exception": "handle_exception"})
        g.add_edge("handle_exception", "finish")
        g.add_edge("finish", END)
        return g.compile()
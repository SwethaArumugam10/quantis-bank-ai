import logging
import uuid
from types import SimpleNamespace
from typing import TypedDict
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from sqlalchemy.orm import Session
from app.models.schemas import DecisionRequest
from app.models.trade import Trade
from app.services.audit_service import AuditService
from app.services.trade_service import TradeService

logger = logging.getLogger(__name__)

class ApprovalState(TypedDict, total=False):
    trade_id: str
    trade_ref: str
    decision: dict        # {"decision", "approver", "comment"} supplied on resume
    outcome: str

class ApprovalGate:
    def __init__(self, db: Session, checkpointer):
        self.db = db
        self.trades = TradeService(db)
        self.graph = self._build(checkpointer)

    # ---- nodes ----
    def open_gate(self, state: ApprovalState) -> dict:
        trade = self.trades.get(uuid.UUID(state["trade_id"]))
        if trade.status != "PENDING_APPROVAL":
            return {"trade_ref": trade.trade_ref, "outcome": "NOT_PENDING"}
        # Reset keys: this thread may have run before (e.g. after an exception retry).
        return {"trade_ref": trade.trade_ref, "outcome": "WAITING", "decision": {}}

    def await_decision(self, state: ApprovalState) -> dict:
        # Nothing before this line: the node re-executes from the top when resumed.
        answer = interrupt({"trade_id": state["trade_id"], "trade_ref": state["trade_ref"],
                            "needs": "approver decision"})
        return {"decision": answer}

    def apply_decision(self, state: ApprovalState) -> dict:
        d = state["decision"]
        body = DecisionRequest(decision=d["decision"], comment=d.get("comment"))
        approver = SimpleNamespace(username=d["approver"])   # already authenticated by the API
        trade = self.trades.decide(uuid.UUID(state["trade_id"]), body, approver)
        return {"outcome": trade.status}

    @staticmethod
    def route_after_open(state: ApprovalState) -> str:
        return "end" if state.get("outcome") == "NOT_PENDING" else "await_decision"

    def _build(self, checkpointer):
        g = StateGraph(ApprovalState)
        g.add_node("open_gate", self.open_gate)
        g.add_node("await_decision", self.await_decision)
        g.add_node("apply_decision", self.apply_decision)
        g.add_edge(START, "open_gate")
        g.add_conditional_edges("open_gate", self.route_after_open,
                                {"await_decision": "await_decision", "end": END})
        g.add_edge("await_decision", "apply_decision")
        g.add_edge("apply_decision", END)
        return g.compile(checkpointer=checkpointer)

    # ---- public API ----
    @staticmethod
    def _config(trade_id) -> dict:
        return {"configurable": {"thread_id": f"approval:{trade_id}"}}

    def is_waiting(self, trade_id) -> bool:
        return bool(self.graph.get_state(self._config(trade_id)).next)   # next nodes pending = paused

    def start(self, trade_id) -> bool:
        """Open the pause for a trade. Idempotent: an existing pause is left untouched."""
        if self.is_waiting(trade_id):
            return True
        self.graph.invoke({"trade_id": str(trade_id)}, self._config(trade_id))
        waiting = self.is_waiting(trade_id)
        if waiting:
            AuditService.record(self.db, "approval.gate_opened", "trade", str(trade_id),
                                actor="agent:approval_gate",
                                details={"thread_id": f"approval:{trade_id}"})
            self.db.commit()
        return waiting

    def resume(self, trade_id, body: DecisionRequest, approver) -> Trade | None:
        """Returns the trade, or None when no paused thread exists (caller falls back)."""
        if not self.is_waiting(trade_id):
            return None
        trade = self.trades.get(trade_id)
        self.trades.validate_approval_actor(trade, approver)
        self.graph.invoke(
            Command(resume={"decision": body.decision.value, "approver": approver.username,
                            "comment": body.comment}),
            self._config(trade_id))
        return self.trades.get(trade_id)
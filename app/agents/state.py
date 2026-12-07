import operator
from typing import Annotated, TypedDict

class TradeState(TypedDict, total=False):
    trade_id: str
    trade: dict
    checks: list[dict]
    new_status: str
    policy_evidence: list[dict]
    explanation: str

class WorkflowState(TypedDict, total=False):
    trade_id: str
    trade: dict
    trade_status: str
    stage: str
    checks: list[dict]
    explanation: str
    exception_id: str
    outcome: str
    events: Annotated[list[str], operator.add]   # reducer: new events are appended, not overwritten

def snapshot_trade(trade) -> dict:
    return {
        "trade_id": str(trade.id), "trade_ref": trade.trade_ref, "trade_type": trade.trade_type,
        "counterparty": trade.counterparty, "currency": trade.currency,
        "notional": str(trade.notional), "trade_date": trade.trade_date.isoformat(),
        "settlement_date": trade.settlement_date.isoformat(),
    }
from typing import Literal, NotRequired, TypedDict

from app.models.rag_schemas import Citation
from app.rag.vector_store import SearchHit


class AgentState(TypedDict):
    question: str
    doc_type: NotRequired[str | None]
    username: NotRequired[str]
    hits: NotRequired[list[SearchHit]]
    answer: NotRequired[str]
    grounded: NotRequired[bool]
    citations: NotRequired[list[Citation]]
    usage: NotRequired[dict[str, int]]


class TradeSnapshot(TypedDict):
    trade_ref: str
    trade_type: str
    counterparty: str
    currency: str
    notional: str
    trade_date: str
    settlement_date: str


class TradeCheck(TypedDict):
    name: str
    status: Literal["pass", "review", "fail"]
    detail: str


class PolicyEvidence(TypedDict):
    doc_id: str
    title: str
    text: str


class TradeState(TypedDict):
    trade_id: str
    trade: NotRequired[TradeSnapshot]
    checks: NotRequired[list[TradeCheck]]
    new_status: NotRequired[str]
    policy_evidence: NotRequired[list[PolicyEvidence]]
    explanation: NotRequired[str]

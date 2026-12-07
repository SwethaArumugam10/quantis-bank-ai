import uuid
from fastapi import APIRouter, Depends, Query
from app.api.deps import (
    get_approval_gate, get_current_user, get_trade_service, require_roles,
)
from app.models.schemas import (
    DecisionRequest, TradeCreate, TradeRead, TradeStatus, TradeUpdate,
)
from app.models.user import User
from app.services.trade_service import TradeService

router = APIRouter(prefix="/api/v1/trades", tags=["trades"])

@router.post("", response_model=TradeRead, status_code=201)
def create_trade(
    body: TradeCreate,
    svc: TradeService = Depends(get_trade_service),
    user: User = Depends(require_roles("trader", "ops", "admin")),
):
    return svc.create(body, user.username)

@router.get("", response_model=list[TradeRead], dependencies=[Depends(get_current_user)])
def list_trades(
    status: TradeStatus | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    svc: TradeService = Depends(get_trade_service),
):
    return svc.list(status.value if status else None, limit, offset)

@router.get("/{trade_id}", response_model=TradeRead, dependencies=[Depends(get_current_user)])
def get_trade(trade_id: uuid.UUID, svc: TradeService = Depends(get_trade_service)):
    return svc.get(trade_id)

@router.patch("/{trade_id}", response_model=TradeRead)
def update_trade(
    trade_id: uuid.UUID,
    body: TradeUpdate,
    svc: TradeService = Depends(get_trade_service),
    user: User = Depends(require_roles("trader", "ops", "admin")),
):
    return svc.update(trade_id, body, user.username)

@router.post("/{trade_id}/cancel", response_model=TradeRead)
def cancel_trade(
    trade_id: uuid.UUID,
    svc: TradeService = Depends(get_trade_service),
    user: User = Depends(require_roles("ops", "admin")),
):
    return svc.cancel(trade_id, user.username)

@router.post("/{trade_id}/decision", response_model=TradeRead)
def decide_trade(
    trade_id: uuid.UUID,
    body: DecisionRequest,
    svc: TradeService = Depends(get_trade_service),
    gate=Depends(get_approval_gate),
    user: User = Depends(require_roles("approver")),
):
    if gate:
        trade = gate.resume(trade_id, body, user)
        if trade:
            return trade
    return svc.decide(trade_id, body, user)
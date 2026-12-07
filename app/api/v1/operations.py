import uuid

from fastapi import APIRouter, Depends, Query

from app.api.deps import (
    get_current_user,
    get_exception_service,
    get_payment_service,
    get_settlement_service,
    get_workflow_service,
    require_roles,
)
from app.models.ops_schemas import (
    ExceptionRead,
    PaymentRead,
    ResolveRequest,
    SettlementRead,
    WorkflowResult,
)
from app.models.user import User
from app.services.exception_service import ExceptionService
from app.services.payment_service import PaymentService
from app.services.settlement_service import SettlementService
from app.services.workflow_service import WorkflowService

router = APIRouter(prefix="/api/v1", tags=["operations"])


@router.post("/trades/{trade_id}/run", response_model=WorkflowResult)
def run_workflow(
    trade_id: uuid.UUID,
    svc: WorkflowService = Depends(get_workflow_service),
    user: User = Depends(require_roles("ops", "admin")),
):
    return svc.run(trade_id, user.username)


@router.get(
    "/trades/{trade_id}/payment",
    response_model=PaymentRead,
    dependencies=[Depends(get_current_user)],
)
def get_payment(trade_id: uuid.UUID, svc: PaymentService = Depends(get_payment_service)):
    return svc.view(trade_id)


@router.get(
    "/trades/{trade_id}/settlement",
    response_model=SettlementRead,
    dependencies=[Depends(get_current_user)],
)
def get_settlement(
    trade_id: uuid.UUID,
    svc: SettlementService = Depends(get_settlement_service),
):
    return svc.view(trade_id)


@router.get(
    "/exceptions",
    response_model=list[ExceptionRead],
    dependencies=[Depends(get_current_user)],
)
def list_exceptions(
    status: str | None = Query(None, pattern="^(OPEN|RESOLVED)$"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    svc: ExceptionService = Depends(get_exception_service),
):
    return svc.list(status, limit, offset)


@router.get(
    "/exceptions/{exception_id}",
    response_model=ExceptionRead,
    dependencies=[Depends(get_current_user)],
)
def get_exception(
    exception_id: uuid.UUID,
    svc: ExceptionService = Depends(get_exception_service),
):
    return svc.get(exception_id)


@router.post("/exceptions/{exception_id}/resolve", response_model=ExceptionRead)
def resolve_exception(
    exception_id: uuid.UUID,
    body: ResolveRequest,
    svc: ExceptionService = Depends(get_exception_service),
    user: User = Depends(require_roles("ops", "admin")),
):
    return svc.resolve(exception_id, body.action.value, body.note, user.username)

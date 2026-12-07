import uuid

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_audit_service, get_trade_service, require_roles
from app.models.governance_schemas import ApprovalRead, AuditRead
from app.services.audit_service import AuditService
from app.services.trade_service import TradeService

router = APIRouter(prefix="/api/v1", tags=["governance"])


@router.get(
    "/approvals",
    response_model=list[ApprovalRead],
    dependencies=[Depends(require_roles("approver", "ops", "admin"))],
)
def list_approvals(
    status: str | None = Query(
        "PENDING",
        pattern="^(PENDING|APPROVED|REJECTED|WITHDRAWN)$",
    ),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    svc: TradeService = Depends(get_trade_service),
):
    return svc.list_approvals(status, limit, offset)


@router.get(
    "/audit",
    response_model=list[AuditRead],
    dependencies=[Depends(require_roles("ops", "admin"))],
)
def search_audit(
    entity_type: str | None = None,
    entity_id: str | None = None,
    correlation_id: str | None = None,
    action: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    svc: AuditService = Depends(get_audit_service),
):
    return svc.list(entity_type, entity_id, correlation_id, action, limit, offset)


@router.get(
    "/trades/{trade_id}/audit",
    response_model=list[AuditRead],
    dependencies=[Depends(require_roles("ops", "admin"))],
)
def trade_timeline(
    trade_id: uuid.UUID,
    svc: AuditService = Depends(get_audit_service),
):
    return svc.list("trade", str(trade_id), limit=200, ascending=True)

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ApprovalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    trade_id: UUID
    requested_by: str
    status: str
    decided_by: str | None
    decision_comment: str | None
    requested_at: datetime
    decided_at: datetime | None


class AuditRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    occurred_at: datetime
    correlation_id: str
    actor: str
    action: str
    entity_type: str
    entity_id: str
    from_status: str | None
    to_status: str | None
    details: dict | None

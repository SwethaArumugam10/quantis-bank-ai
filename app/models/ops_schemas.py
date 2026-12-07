from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer


class WorkflowResult(BaseModel):
    trade_id: UUID
    outcome: str | None
    trade_status: str | None
    exception_id: str | None
    events: list[str]
    issues: list[dict]
    explanation: str | None


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    payment_ref: str
    currency: str
    amount: Decimal
    beneficiary: str
    beneficiary_account: str
    value_date: date
    status: str
    reject_reason: str | None
    created_at: datetime

    @field_serializer("beneficiary_account")
    def mask_account(self, value: str) -> str:
        return "****" + value[-4:]


class SettlementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_id: UUID
    expected_date: date
    status: str
    confirmed_at: datetime | None
    failure_reason: str | None


class ExceptionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    trade_id: UUID
    stage: str
    category: str
    severity: str
    detail: str
    suggested_action: str
    explanation: str | None
    status: str
    created_at: datetime
    resolved_at: datetime | None
    resolved_by: str | None
    resolution_action: str | None
    resolution_note: str | None


class ResolveAction(str, Enum):
    RETRY = "RETRY"
    CANCEL = "CANCEL"


class ResolveRequest(BaseModel):
    action: ResolveAction
    note: str = Field(min_length=3, max_length=500)

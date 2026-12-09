from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator

class TradeType(str, Enum):
    FX_SPOT = "FX_SPOT"
    FX_FORWARD = "FX_FORWARD"
    BOND = "BOND"

class TradeStatus(str, Enum):
    PENDING_VERIFICATION = "PENDING_VERIFICATION"
    VERIFIED = "VERIFIED"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SETTLED = "SETTLED"
    EXCEPTION = "EXCEPTION"
    CANCELLED = "CANCELLED"

class TradeStatus(str, Enum):
    PENDING_VERIFICATION = "PENDING_VERIFICATION"
    VERIFIED = "VERIFIED"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SETTLED = "SETTLED"
    EXCEPTION = "EXCEPTION"
    CANCELLED = "CANCELLED"
    PAYMENT_VALIDATED = "PAYMENT_VALIDATED"
class TradeCreate(BaseModel):
    trade_type: TradeType
    counterparty: str = Field(min_length=2, max_length=120)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    notional: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    price: Decimal = Field(gt=0, max_digits=18, decimal_places=6)
    trade_date: date
    settlement_date: date

    @model_validator(mode="after")
    def settlement_not_before_trade(self):
        if self.settlement_date < self.trade_date:
            raise ValueError("settlement_date cannot be before trade_date")
        return self

class TradeUpdate(BaseModel):
    counterparty: str | None = Field(default=None, min_length=2, max_length=120)
    notional: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=2)
    price: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)
    settlement_date: date | None = None

class TradeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    trade_ref: str
    trade_type: TradeType
    counterparty: str
    currency: str
    notional: Decimal
    price: Decimal
    trade_date: date
    settlement_date: date
    status: TradeStatus
    created_by: str
    created_at: datetime
    updated_at: datetime


class Role(str, Enum):
    TRADER = "trader"
    OPS = "ops"
    APPROVER = "approver"
    ADMIN = "admin"

class UserCreate(BaseModel):
    username: str = Field(pattern=r"^[a-z0-9_.-]{3,50}$")
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=72)
    role: Role

class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    username: str
    full_name: str
    role: Role
    is_active: bool
    created_at: datetime

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

class Decision(str, Enum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"

class DecisionRequest(BaseModel):
    decision: Decision
    comment: str | None = Field(default=None, max_length=500)

PAYMENT_VALIDATED = "PAYMENT_VALIDATED"
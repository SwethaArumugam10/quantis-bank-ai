import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.trade import Trade

class TradeRepository:
    def __init__(self, db: Session):
        self.db = db

    def add(self, trade: Trade) -> Trade:
        self.db.add(trade)
        self.db.flush()
        return trade

    def get(self, trade_id: uuid.UUID) -> Trade | None:
        return self.db.get(Trade, trade_id)

    def list(self, status: str | None, limit: int, offset: int) -> list[Trade]:
        stmt = select(Trade).order_by(Trade.created_at.desc())
        if status:
            stmt = stmt.where(Trade.status == status)
        return list(self.db.scalars(stmt.limit(limit).offset(offset)))
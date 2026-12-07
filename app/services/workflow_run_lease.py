import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.config.settings import settings
from app.models.operations import TradeRunLease

class WorkflowRunLeaseService:
    def __init__(self, bind: Engine):
        self._sessions = sessionmaker(
            bind=bind,
            autoflush=False,
            expire_on_commit=False,
        )

    def acquire(self, trade_id: uuid.UUID, owner: str) -> bool:
        now = datetime.now(timezone.utc)
        db = self._sessions()
        try:
            lease = db.scalar(
                select(TradeRunLease)
                .where(TradeRunLease.trade_id == trade_id)
                .with_for_update()
            )
            if lease is None:
                lease = TradeRunLease(
                    trade_id=trade_id,
                    owner=owner,
                    expires_at=now + timedelta(
                        seconds=settings.run_lock_ttl_seconds
                    ),
                )
                db.add(lease)
            elif lease.owner is not None and lease.expires_at > now:
                db.rollback()
                return False
            else:
                lease.owner = owner
                lease.expires_at = now + timedelta(
                    seconds=settings.run_lock_ttl_seconds
                )
            db.commit()
            return True
        except IntegrityError:
            db.rollback()
            return False
        finally:
            db.close()

    def owns(self, trade_id: uuid.UUID, owner: str) -> bool:
        now = datetime.now(timezone.utc)
        db = self._sessions()
        try:
            return (
                db.scalar(
                    select(TradeRunLease.trade_id).where(
                        TradeRunLease.trade_id == trade_id,
                        TradeRunLease.owner == owner,
                        TradeRunLease.expires_at > now,
                    )
                )
                is not None
            )
        finally:
            db.close()

    def release(self, trade_id: uuid.UUID, owner: str) -> bool:
        now = datetime.now(timezone.utc)
        db = self._sessions()
        try:
            result = db.execute(
                update(TradeRunLease)
                .where(
                    TradeRunLease.trade_id == trade_id,
                    TradeRunLease.owner == owner,
                )
                .values(owner=None, expires_at=now)
            )
            db.commit()
            return result.rowcount == 1
        finally:
            db.close()

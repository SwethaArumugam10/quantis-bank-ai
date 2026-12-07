from sqlalchemy import text

ACQUIRE = text("""
    INSERT INTO trade_locks (trade_id, owner, acquired_at, expires_at)
    VALUES (:tid, :owner, now(), now() + make_interval(secs => :ttl))
    ON CONFLICT (trade_id) DO UPDATE
        SET owner = EXCLUDED.owner, acquired_at = now(), expires_at = EXCLUDED.expires_at
        WHERE trade_locks.expires_at < now()
    RETURNING owner
""")
RELEASE = text("DELETE FROM trade_locks WHERE trade_id = :tid AND owner = :owner")


class RunLockService:
    """Lease-based lock with short transactions independent of the caller."""

    def __init__(self, session_factory):
        self.session_factory = session_factory

    def acquire(self, trade_id: str, owner: str, ttl_seconds: float) -> bool:
        with self.session_factory() as session:
            row = session.execute(
                ACQUIRE,
                {"tid": trade_id, "owner": owner, "ttl": ttl_seconds},
            ).first()
            session.commit()
        return row is not None

    def release(self, trade_id: str, owner: str) -> None:
        with self.session_factory() as session:
            session.execute(RELEASE, {"tid": trade_id, "owner": owner})
            session.commit()

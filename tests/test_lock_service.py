from sqlalchemy.orm import sessionmaker

from app.services.lock_service import RunLockService


def test_run_lock_excludes_other_owners_until_release(db_session):
    locks = RunLockService(sessionmaker(bind=db_session.get_bind()))

    assert locks.acquire("trade-lock-test", "owner-1", 60)
    assert not locks.acquire("trade-lock-test", "owner-2", 60)

    locks.release("trade-lock-test", "owner-2")
    assert not locks.acquire("trade-lock-test", "owner-2", 60)

    locks.release("trade-lock-test", "owner-1")
    assert locks.acquire("trade-lock-test", "owner-2", 60)

import signal

from app.agents.factory import build_workflow_service
from app.db.session import SessionLocal
from app.utils.logging import setup_logging
from worker.runner import Worker


def main() -> None:
    setup_logging()
    worker = Worker(SessionLocal, build_workflow_service)
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: worker.stop())
    worker.loop()


if __name__ == "__main__":
    main()

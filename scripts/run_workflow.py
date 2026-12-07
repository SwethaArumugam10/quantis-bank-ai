import json
import sys
from app.agents.factory import build_workflow
from app.db.session import SessionLocal
from app.utils.logging import setup_logging

def main():
    setup_logging()
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m scripts.run_workflow <trade_id>")
    with SessionLocal() as db:
        result = build_workflow(db).invoke({"trade_id": sys.argv[1]})
    print(json.dumps({
        "outcome": result.get("outcome"),
        "trade_status": result.get("trade_status"),
        "exception_id": result.get("exception_id"),
        "events": result.get("events"),
        "issues": [c for c in result.get("checks", []) if c["status"] != "pass"],
        "explanation": result.get("explanation"),
    }, indent=2))

if __name__ == "__main__":
    main()
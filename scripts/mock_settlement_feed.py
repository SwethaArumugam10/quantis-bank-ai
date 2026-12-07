import sys
from app.db.session import SessionLocal
from app.services.settlement_service import SettlementService

def main():
    if len(sys.argv) < 3 or sys.argv[2] not in ("settled", "failed"):
        sys.exit("Usage: python -m scripts.mock_settlement_feed <trade_id> settled|failed")
    with SessionLocal() as db:
        svc = SettlementService(db)
        row = svc.confirm(sys.argv[1]) if sys.argv[2] == "settled" else svc.fail(
            sys.argv[1], "Counterparty did not deliver funds")
    print(row)

if __name__ == "__main__":
    main()
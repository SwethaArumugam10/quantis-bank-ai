from sqlalchemy import select
from app.agents.rules import APPROVED_COUNTERPARTIES
from app.db.session import SessionLocal
from app.models.operations import StandingInstruction

CURRENCIES = ["EUR", "USD", "GBP"]
INACTIVE = {("HSBC", "GBP")}   # deliberate: lets us test the "inactive SSI" failure

def main():
    created = 0
    with SessionLocal() as db:
        for cp in sorted(APPROVED_COUNTERPARTIES):
            for ccy in CURRENCIES:
                exists = db.scalar(select(StandingInstruction).where(
                    StandingInstruction.counterparty == cp, StandingInstruction.currency == ccy))
                if exists:
                    continue
                db.add(StandingInstruction(
                    counterparty=cp, currency=ccy,
                    account_number=f"MOCK-{cp.replace(' ', '')[:4].upper()}-{ccy}-0001",
                    bank_bic="MOCKGB2L", is_active=(cp, ccy) not in INACTIVE,
                ))
                created += 1
        db.commit()
    print(f"Seeded {created} standing instruction(s).")

if __name__ == "__main__":
    main()
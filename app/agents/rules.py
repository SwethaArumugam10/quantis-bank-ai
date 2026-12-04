from dataclasses import asdict, dataclass
from datetime import date, timedelta
from decimal import Decimal

APPROVED_COUNTERPARTIES = {"Barclays", "HSBC", "JPMorgan", "Deutsche Bank", "BNP Paribas"}
APPROVAL_THRESHOLD = Decimal("5000000")

@dataclass
class Check:
    name: str
    status: str   # "pass" | "review" | "fail"
    detail: str

    def to_dict(self) -> dict:
        return asdict(self)

def add_business_days(start: date, days: int) -> date:
    d = start
    while days > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            days -= 1
    return d

def run_trade_checks(trade: dict) -> list[Check]:
    trade_date = date.fromisoformat(trade["trade_date"])
    settle = date.fromisoformat(trade["settlement_date"])
    notional = Decimal(trade["notional"])
    checks: list[Check] = []

    if trade["counterparty"] in APPROVED_COUNTERPARTIES:
        checks.append(Check("counterparty_approved", "pass", "Counterparty is on the approved list"))
    else:
        checks.append(Check("counterparty_approved", "fail",
                            f"{trade['counterparty']} is not on the approved counterparty list"))

    if settle < trade_date:
        checks.append(Check("settlement_date_valid", "fail", "Settlement date is before trade date"))
    elif settle.weekday() >= 5:
        checks.append(Check("settlement_date_valid", "fail", f"Settlement date {settle} is a weekend"))
    else:
        checks.append(Check("settlement_date_valid", "pass", "Settlement date is a weekday after trade date"))

    if trade["trade_type"] == "FX_SPOT":
        expected = add_business_days(trade_date, 2)
        if settle == expected:
            checks.append(Check("standard_settlement_cycle", "pass", "Settles T+2"))
        else:
            checks.append(Check("standard_settlement_cycle", "review",
                                f"Non-standard cycle: expected {expected} (T+2), got {settle}"))

    if notional > APPROVAL_THRESHOLD:
        checks.append(Check("notional_within_limit", "review",
                            f"Notional {notional} exceeds {APPROVAL_THRESHOLD}: approver sign-off required"))
    else:
        checks.append(Check("notional_within_limit", "pass", "Notional within auto-verify limit"))

    return checks

def decide_status(checks: list[Check]) -> str:
    if any(c.status == "fail" for c in checks):
        return "EXCEPTION"
    if any(c.status == "review" for c in checks):
        return "PENDING_APPROVAL"
    return "VERIFIED"
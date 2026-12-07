from decimal import Decimal
from app.agents.rules import Check

def _mask(account: str) -> str:
    return "****" + account[-4:]    # never put full account numbers in logs or LLM prompts

def check_standing_instruction(ssi: dict | None) -> list[Check]:
    if ssi is None:
        return [Check("ssi_on_file", "fail", "No standing settlement instruction on file for this counterparty and currency")]
    checks = [Check("ssi_on_file", "pass", "Standing instruction found")]
    if ssi["is_active"]:
        checks.append(Check("ssi_active", "pass", "Standing instruction is active"))
    else:
        checks.append(Check("ssi_active", "fail", "Standing instruction exists but is inactive"))
    return checks

def check_instruction(trade: dict, ssi: dict, payment: dict) -> list[Check]:
    checks = []
    if payment["beneficiary_account"] == ssi["account_number"]:
        checks.append(Check("payment_account_matches_ssi", "pass", "Payment account matches the current SSI"))
    else:
        checks.append(Check("payment_account_matches_ssi", "fail",
                            f"Payment account {_mask(payment['beneficiary_account'])} differs from current SSI "
                            f"{_mask(ssi['account_number'])} (stale instruction)"))
    if payment["value_date"] == trade["settlement_date"]:
        checks.append(Check("payment_value_date", "pass", "Value date equals settlement date"))
    else:
        checks.append(Check("payment_value_date", "fail",
                            f"Value date {payment['value_date']} differs from settlement date {trade['settlement_date']}"))
    if Decimal(payment["amount"]) == Decimal(trade["notional"]):
        checks.append(Check("payment_amount", "pass", "Payment amount equals trade notional"))
    else:
        checks.append(Check("payment_amount", "fail",
                            f"Payment amount {payment['amount']} differs from notional {trade['notional']}"))
    return checks
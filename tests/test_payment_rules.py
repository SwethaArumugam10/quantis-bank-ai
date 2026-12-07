from app.agents.exception_rules import classify
from app.agents.payment_rules import check_instruction, check_standing_instruction

SSI = {"account_number": "MOCK-BARC-EUR-0001", "is_active": True}
TRADE = {"notional": "1000000.00", "settlement_date": "2026-12-07"}
PAYMENT = {"beneficiary_account": "MOCK-BARC-EUR-0001", "value_date": "2026-12-07", "amount": "1000000.00"}

def _failed(checks):
    return {c.name for c in checks if c.status == "fail"}

def test_missing_ssi_fails():
    assert _failed(check_standing_instruction(None)) == {"ssi_on_file"}

def test_inactive_ssi_fails():
    assert _failed(check_standing_instruction({**SSI, "is_active": False})) == {"ssi_active"}

def test_matching_instruction_passes():
    assert _failed(check_instruction(TRADE, SSI, PAYMENT)) == set()

def test_stale_account_fails_and_is_masked():
    checks = check_instruction(TRADE, SSI, {**PAYMENT, "beneficiary_account": "MOCK-OLD-EUR-9999"})
    failed = [c for c in checks if c.status == "fail"]
    assert [c.name for c in failed] == ["payment_account_matches_ssi"]
    assert "MOCK-OLD" not in failed[0].detail and "9999" in failed[0].detail

def test_value_date_and_amount_mismatch_fail():
    bad = {**PAYMENT, "value_date": "2026-12-08", "amount": "999.00"}
    assert _failed(check_instruction(TRADE, SSI, bad)) == {"payment_value_date", "payment_amount"}

def test_classify_picks_most_severe():
    failing = [{"name": "settlement_date_valid", "detail": "weekend"},
               {"name": "counterparty_approved", "detail": "unknown bank"}]
    info = classify(failing)
    assert info["category"] == "COUNTERPARTY" and info["severity"] == "HIGH"
    assert "weekend" in info["detail"] and "unknown bank" in info["detail"]
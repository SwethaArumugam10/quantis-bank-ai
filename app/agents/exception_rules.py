SEVERITY_RANK = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}

# check name -> (category, severity, suggested action). In production this playbook is
# configuration owned by Operations, not code.
PLAYBOOK = {
    "counterparty_approved": ("COUNTERPARTY", "HIGH",
        "Reject the trade or re-book with an approved counterparty, and report to Compliance."),
    "settlement_date_valid": ("SETTLEMENT_DATE", "MEDIUM",
        "Correct the settlement date with the front office and re-submit the trade."),
    "ssi_on_file": ("STANDING_INSTRUCTION", "HIGH",
        "Request SSI setup from Static Data. Do not release any payment until it exists."),
    "ssi_active": ("STANDING_INSTRUCTION", "HIGH",
        "Ask Static Data to confirm or reactivate the SSI. Do not release payment meanwhile."),
    "payment_account_matches_ssi": ("PAYMENT_INSTRUCTION", "HIGH",
        "Cancel the stale payment instruction and re-create it from the current SSI."),
    "payment_value_date": ("PAYMENT_INSTRUCTION", "MEDIUM",
        "Amend the payment value date to match the settlement date."),
    "payment_amount": ("PAYMENT_INSTRUCTION", "HIGH",
        "Investigate the amount mismatch before any release."),
    "settlement_confirmation": ("FAILED_SETTLEMENT", "HIGH",
        "Contact the counterparty within 2 hours and log the contact. "
        "Escalate to the Head of Operations if unresolved after 2 business days."),
    "workflow_error": ("WORKFLOW_ERROR", "HIGH",
        "Find the failure in the audit trail using the correlation ID, fix the cause, then retry the workflow."),
}
DEFAULT = ("UNCLASSIFIED", "MEDIUM", "Route to Operations for manual investigation.")

def classify(failing: list[dict]) -> dict:
    """Pick the most severe failing check as primary; keep every failure in the detail text."""
    primary = max(failing, key=lambda c: SEVERITY_RANK[PLAYBOOK.get(c["name"], DEFAULT)[1]])
    category, severity, action = PLAYBOOK.get(primary["name"], DEFAULT)
    return {
        "category": category, "severity": severity, "suggested_action": action,
        "detail": "; ".join(c["detail"] for c in failing),
    }
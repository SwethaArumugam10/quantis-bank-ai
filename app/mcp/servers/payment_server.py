import sys
from typing import Literal

from mcp.server.fastmcp import FastMCP

from app.mcp.common import run_tool
from app.services.payment_service import PaymentService
from app.utils.logging import setup_logging

mcp = FastMCP("quantis-payments")


@mcp.tool()
def get_standing_instruction(counterparty: str, currency: str) -> str:
    """Look up the standing settlement instruction (SSI) for a counterparty and currency.
    Returns null data if none is on file."""
    return run_tool(
        lambda db: PaymentService(db).get_standing_instruction(counterparty, currency)
    )


@mcp.tool()
def create_payment(
    trade_id: str,
    trade_ref: str,
    counterparty: str,
    currency: str,
    notional: str,
    settlement_date: str,
) -> str:
    """Create the payment instruction for a trade. Idempotent: one payment per trade.
    notional is a decimal string; settlement_date is ISO yyyy-mm-dd."""
    trade = {
        "trade_id": trade_id,
        "trade_ref": trade_ref,
        "counterparty": counterparty,
        "currency": currency,
        "notional": notional,
        "settlement_date": settlement_date,
    }
    return run_tool(lambda db: PaymentService(db).create_payment(trade))


@mcp.tool()
def set_payment_status(
    payment_ref: str,
    status: Literal["VALIDATED", "REJECTED"],
    reason: str | None = None,
) -> str:
    """Mark a payment VALIDATED or REJECTED after checks. reason is required context for REJECTED."""
    return run_tool(
        lambda db: PaymentService(db).set_status(payment_ref, status, reason)
    )


if __name__ == "__main__":
    setup_logging(sys.stderr)
    mcp.run()

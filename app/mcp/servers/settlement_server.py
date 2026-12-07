import sys

from mcp.server.fastmcp import FastMCP

from app.mcp.common import run_tool
from app.services.settlement_service import SettlementService
from app.utils.logging import setup_logging

mcp = FastMCP("quantis-settlements")


@mcp.tool()
def ensure_settlement(trade_id: str, expected_date: str) -> str:
    """Return the settlement record for a trade, creating it if missing. expected_date is ISO yyyy-mm-dd."""
    return run_tool(
        lambda db: SettlementService(db).ensure_settlement(trade_id, expected_date)
    )


@mcp.tool()
def mark_settlement_failed(trade_id: str, reason: str) -> str:
    """Mark a PENDING settlement as FAILED, for example after the 16:00 UTC cutoff passes."""
    return run_tool(lambda db: SettlementService(db).fail(trade_id, reason))


if __name__ == "__main__":
    setup_logging(sys.stderr)
    mcp.run()

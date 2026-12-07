import sys

from mcp.server.fastmcp import FastMCP

from app.mcp.common import run_tool
from app.services.investigation_service import InvestigationService
from app.utils.logging import setup_logging

mcp = FastMCP("quantis-trades")


@mcp.tool()
def get_trade(trade_id: str) -> str:
    """Read-only. Core facts and current status of a trade."""
    return run_tool(lambda db: InvestigationService(db).get_trade(trade_id))


@mcp.tool()
def get_trade_payment(trade_id: str) -> str:
    """Read-only. The payment instruction for a trade (account masked). Null data if none exists."""
    return run_tool(lambda db: InvestigationService(db).get_trade_payment(trade_id))


@mcp.tool()
def get_trade_settlement(trade_id: str) -> str:
    """Read-only. Settlement status, expected date and any failure reason. Null data if none exists."""
    return run_tool(lambda db: InvestigationService(db).get_trade_settlement(trade_id))


@mcp.tool()
def get_exception_history(trade_id: str) -> str:
    """Read-only. The most recent exception tickets raised for a trade."""
    return run_tool(lambda db: InvestigationService(db).get_exception_history(trade_id))


if __name__ == "__main__":
    setup_logging(sys.stderr)
    mcp.run()

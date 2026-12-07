import uvicorn

from app.config.settings import settings
from app.mcp.auth import BearerAuthMiddleware
from app.mcp.servers.trade_server import mcp
from app.utils.logging import setup_logging


def build_app():
    if len(settings.mcp_trade_token) < 24:
        raise RuntimeError("MCP_TRADE_TOKEN must be set (at least 24 characters)")
    return BearerAuthMiddleware(
        mcp.streamable_http_app(),
        settings.mcp_trade_token,
    )


if __name__ == "__main__":
    setup_logging()
    uvicorn.run(build_app(), host="127.0.0.1", port=8002)

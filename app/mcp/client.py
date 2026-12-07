import asyncio
import json
import logging
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamablehttp_client

from app.config.settings import settings
from app.utils.retry import retry_call
from app.utils.errors import (
    BusinessRuleError,
    ConflictError,
    ExternalServiceError,
    NotFoundError,
)

logger = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[2]
MCP_RETRY_BASE_SECONDS = 0.25
MCP_RETRY_MAX_SECONDS = 1.0
T = TypeVar("T")

ERROR_MAP = {
    "not_found": NotFoundError,
    "conflict": ConflictError,
    "business_rule_violation": BusinessRuleError,
}


class MCPClient:
    """Synchronous wrapper around the async MCP client.

    Starts the server subprocess per call: simple and isolated, but adds startup latency.
    Production keeps a long-lived connection to a remote server instead.
    """

    def __init__(self, server_module: str):
        self.server_module = server_module
        self.params = StdioServerParameters(
            command=sys.executable,
            args=["-m", server_module],
            cwd=str(PROJECT_ROOT),
        )

    async def _call(self, tool: str, arguments: dict):
        async with stdio_client(self.params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await session.call_tool(tool, arguments)

    async def _list(self):
        async with stdio_client(self.params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await session.list_tools()

    def _transport(self, tool: str, arguments: dict):
        return asyncio.run(
            asyncio.wait_for(
                self._call(tool, arguments),
                timeout=settings.mcp_timeout_seconds,
            )
        )

    def _retry_transport(self, operation: str, call: Callable[[], T]) -> T:
        try:
            return retry_call(
                call,
                attempts=settings.mcp_retry_attempts,
                base_delay=MCP_RETRY_BASE_SECONDS,
                max_delay=MCP_RETRY_MAX_SECONDS,
            )
        except Exception as exc:
            logger.error(
                "mcp transport failed server=%s operation=%s attempts=%d",
                self.server_module,
                operation,
                settings.mcp_retry_attempts,
            )
            raise ExternalServiceError("MCP server unavailable") from exc

    def call(self, tool: str, arguments: dict):
        try:
            result = retry_call(
                lambda: self._transport(tool, arguments),
                attempts=settings.mcp_retry_attempts,
                base_delay=0.5,
                max_delay=4.0,
            )
        except Exception as exc:
            logger.error(
                "mcp call failed server=%s tool=%s error_type=%s",
                self.server_module,
                tool,
                type(exc).__name__,
            )
            raise ExternalServiceError("MCP server unavailable") from exc

        if result.isError or not result.content:
            raise ExternalServiceError("MCP tool returned an error")
        envelope = json.loads(result.content[0].text)
        if envelope["ok"]:
            return envelope["data"]
        err = envelope["error"]
        raise ERROR_MAP.get(err["code"], ExternalServiceError)(err["message"])

    def list_tools(self) -> list[dict]:
        tools = self._retry_transport(
            "list_tools",
            lambda: asyncio.run(
                asyncio.wait_for(
                    self._list(), timeout=settings.mcp_timeout_seconds
                )
            ),
        )
        return [
            {"name": tool.name, "description": tool.description, "schema": tool.inputSchema}
            for tool in tools.tools
        ]


class HTTPMCPClient(MCPClient):
    """Same call/list_tools interface, but uses HTTP with bearer authentication."""

    def __init__(self, url: str, token: str):
        self.server_module = url
        self.url = url
        self.headers = {"Authorization": f"Bearer {token}"}

    async def _call(self, tool: str, arguments: dict):
        async with streamablehttp_client(self.url, headers=self.headers) as (
            read,
            write,
            _,
        ):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await session.call_tool(tool, arguments)

    async def _list(self):
        async with streamablehttp_client(self.url, headers=self.headers) as (
            read,
            write,
            _,
        ):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await session.list_tools()

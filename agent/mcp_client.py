"""MCP client wrapper for connecting to MCP servers via stdio."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import TextContent


@dataclass
class McpToolResult:
    """Result from calling an MCP tool."""
    server_name: str
    tool_name: str
    raw_json: str
    data: Any = None
    error: Optional[str] = None

    def parsed(self) -> Any:
        """Parse and cache the JSON result."""
        if self.data is None and self.raw_json:
            try:
                self.data = json.loads(self.raw_json)
            except json.JSONDecodeError:
                self.data = self.raw_json
        return self.data


class StdioMcpToolRunner:
    """Run MCP tools through stdio server subprocesses."""

    SERVER_MODULES = {
        "mining-news-mcp": "servers.mining_news_mcp.server",
        "mineral-pdf-mcp": "servers.mineral_pdf_mcp.server",
        "lme-price-mcp": "servers.lme_price_mcp.server",
    }

    async def call_tool(self, server_name: str, tool_name: str, arguments: dict) -> McpToolResult:
        """Call an MCP tool by launching the configured stdio server."""
        module = self.SERVER_MODULES.get(server_name)
        if not module:
            return McpToolResult(
                server_name=server_name,
                tool_name=tool_name,
                raw_json="",
                error=f"Unknown server: {server_name}",
            )

        env = os.environ.copy()
        env.setdefault("NEWS_PROVIDER", "mock")
        env.setdefault("PRICE_PROVIDER", "mock")
        project_root = Path(__file__).resolve().parents[1]
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", module],
            env=env,
            cwd=project_root,
        )

        try:
            async with stdio_client(params) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    result = await session.call_tool(tool_name, arguments)
                    raw_json = self._extract_text(result.content)
                    error = raw_json if result.isError else None
                    return McpToolResult(
                        server_name=server_name,
                        tool_name=tool_name,
                        raw_json=raw_json,
                        error=error,
                    )
        except Exception as e:
            return McpToolResult(
                server_name=server_name,
                tool_name=tool_name,
                raw_json="",
                error=str(e),
            )

    @staticmethod
    def _extract_text(content: list[Any]) -> str:
        """Extract text payloads from an MCP tool result."""
        parts: list[str] = []
        for item in content:
            if isinstance(item, TextContent):
                parts.append(item.text)
            elif hasattr(item, "text"):
                parts.append(str(item.text))
            else:
                parts.append(str(item))
        return "\n".join(parts)


class McpClientManager:
    """Manages MCP tool calls to stdio servers."""

    def __init__(self):
        self.runner = StdioMcpToolRunner()

    async def call_tool(self, server_name: str, tool_name: str, arguments: dict) -> McpToolResult:
        return await self.runner.call_tool(server_name, tool_name, arguments)

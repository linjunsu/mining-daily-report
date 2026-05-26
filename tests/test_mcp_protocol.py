"""MCP protocol integration tests."""
from __future__ import annotations

import os

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from agent.mcp_client import McpClientManager


async def _list_tools(module: str) -> list[str]:
    env = os.environ.copy()
    env.setdefault("NEWS_PROVIDER", "mock")
    env.setdefault("PRICE_PROVIDER", "mock")
    params = StdioServerParameters(
        command="python",
        args=["-m", module],
        env=env,
    )
    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            result = await session.list_tools()
            return [tool.name for tool in result.tools]


@pytest.mark.asyncio
async def test_mcp_servers_expose_required_tools():
    assert await _list_tools("servers.mining_news_mcp.server") == [
        "search",
        "fetch_article",
    ]
    assert await _list_tools("servers.mineral_pdf_mcp.server") == [
        "extract_resources",
    ]
    assert await _list_tools("servers.lme_price_mcp.server") == [
        "get_price",
        "get_trend",
    ]


@pytest.mark.asyncio
async def test_agent_client_uses_mcp_stdio_instead_of_direct_provider(monkeypatch):
    from servers.mining_news_mcp import providers

    def fail_if_called():
        raise AssertionError("direct provider path was used")

    monkeypatch.setattr(providers, "get_news_provider", fail_if_called)

    client = McpClientManager()
    result = await client.call_tool(
        "mining-news-mcp",
        "search",
        {"query": "Pilbara lithium mine", "days": 1},
    )

    assert result.error is None
    data = result.parsed()
    assert data["query"] == "Pilbara lithium mine"
    assert data["items"]

"""MCP server for mining news search and article fetching."""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

# Load .env before anything else — required for MCP subprocess on Windows
_dotenv_path = Path(__file__).resolve().parents[2] / ".env"
if _dotenv_path.exists():
    with open(_dotenv_path, "r", encoding="utf-8") as _f:
        for _line in _f:
            _line = _line.strip()
            if not _line or _line.startswith("#") or "=" not in _line:
                continue
            _key, _, _value = _line.partition("=")
            _key = _key.strip()
            _value = _value.strip().strip('"').strip("'")
            if _key and _key not in os.environ:
                os.environ[_key] = _value

from mcp.server import Server, NotificationOptions
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

from .providers import get_news_provider
from .schemas import SearchResult, ArticleResult

server = Server("mining-news-mcp")


@server.list_tools()
async def handle_list_tools() -> list[Tool]:
    return [
        Tool(
            name="search",
            description="搜索矿业新闻，返回与查询关键词匹配的新闻列表。支持按天数和相关性过滤。",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "搜索关键词，例如 'Pilbara lithium mine'",
                    },
                    "days": {
                        "type": "integer",
                        "description": "搜索最近多少天的新闻，例如 1 表示今天",
                        "default": 1,
                    },
                },
                "required": ["query", "days"],
            },
        ),
        Tool(
            name="fetch_article",
            description="根据URL抓取新闻文章正文内容。返回清洗后的文本和元数据。",
            inputSchema={
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "文章的URL地址",
                    },
                },
                "required": ["url"],
            },
        ),
    ]


@server.call_tool()
async def handle_call_tool(name: str, arguments: dict) -> list[TextContent]:
    provider = get_news_provider()

    if name == "search":
        query = arguments.get("query", "")
        days = arguments.get("days", 1)
        result: SearchResult = await provider.search(query=query, days=days)
        return [TextContent(type="text", text=result.model_dump_json(indent=2, ensure_ascii=False))]

    elif name == "fetch_article":
        url = arguments.get("url", "")
        result: ArticleResult = await provider.fetch_article(url=url)
        return [TextContent(type="text", text=result.model_dump_json(indent=2, ensure_ascii=False))]

    else:
        return [TextContent(type="text", text=json.dumps({"error": f"Unknown tool: {name}"}, ensure_ascii=False))]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(
                notification_options=NotificationOptions(),
            ),
        )


if __name__ == "__main__":
    asyncio.run(main())

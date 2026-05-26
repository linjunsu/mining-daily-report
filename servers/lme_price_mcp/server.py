"""MCP server for LME and commodity price queries."""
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

from .providers import get_price_provider
from .schemas import PriceResult, TrendResult


server = Server("lme-price-mcp")


@server.list_tools()
async def handle_list_tools() -> list[Tool]:
    return [
        Tool(
            name="get_price",
            description="查询指定商品在指定日期的价格。支持锂、铜、镍、铁矿石、黄金等商品。返回价格、币种、单位和数据来源。",
            inputSchema={
                "type": "object",
                "properties": {
                    "commodity": {
                        "type": "string",
                        "description": "商品名称，例如 'lithium', 'copper', 'nickel', 'spodumene'",
                    },
                    "date": {
                        "type": "string",
                        "description": "查询日期，格式 YYYY-MM-DD，例如 '2026-05-26'",
                    },
                },
                "required": ["commodity", "date"],
            },
        ),
        Tool(
            name="get_trend",
            description="查询指定商品在一段时间内的价格走势。返回每日价格、涨跌幅和趋势判断（up/down/stable）。",
            inputSchema={
                "type": "object",
                "properties": {
                    "commodity": {
                        "type": "string",
                        "description": "商品名称，例如 'lithium', 'copper'",
                    },
                    "days": {
                        "type": "integer",
                        "description": "统计天数，例如 30 表示最近30天",
                        "default": 30,
                    },
                },
                "required": ["commodity", "days"],
            },
        ),
    ]


@server.call_tool()
async def handle_call_tool(name: str, arguments: dict) -> list[TextContent]:
    provider = get_price_provider()

    if name == "get_price":
        commodity = arguments.get("commodity", "")
        date = arguments.get("date", "")
        result: PriceResult = await provider.get_price(commodity=commodity, date=date)
        return [TextContent(type="text", text=result.model_dump_json(indent=2, ensure_ascii=False))]

    elif name == "get_trend":
        commodity = arguments.get("commodity", "")
        days = arguments.get("days", 30)
        result: TrendResult = await provider.get_trend(commodity=commodity, days=days)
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

"""MCP server for mineral resource extraction from PDF reports."""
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

from .extractor import MockResourceExtractor, ResourceExtractor
from .schemas import ExtractResult


server = Server("mineral-pdf-mcp")


@server.list_tools()
async def handle_list_tools() -> list[Tool]:
    return [
        Tool(
            name="extract_resources",
            description="从矿业技术报告PDF中提取资源量和储量信息，支持NI 43-101标准格式。提取Indicated、Inferred等分类的资源数据。",
            inputSchema={
                "type": "object",
                "properties": {
                    "pdf_url": {
                        "type": "string",
                        "description": "矿业技术报告PDF的URL地址",
                    },
                },
                "required": ["pdf_url"],
            },
        ),
    ]


@server.call_tool()
async def handle_call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name == "extract_resources":
        pdf_url = arguments.get("pdf_url", "")

        # Use mock extractor for demo/fallback; real extractor for actual PDFs
        if pdf_url.startswith("http") and "example.com" not in pdf_url:
            extractor = ResourceExtractor()
        else:
            extractor = MockResourceExtractor()

        result: ExtractResult = await extractor.extract(pdf_url)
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

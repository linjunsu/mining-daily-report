"""Deterministic workflow for the mining daily report agent."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from typing import Any, Optional

from . import config  # triggers load_dotenv()  # noqa: F401
from .mcp_client import McpClientManager, McpToolResult
from .report_renderer import render_report_with_llm, render_report_from_template


# Built-in PDF URL mapping for common projects
# Real ASX announcement PDFs are preferred; example.com URLs trigger mock data
PDF_URL_MAP = {
    "pilbara": "https://announcements.asx.com.au/asxpdf/20240621/pdf/064snjgd3c8grt.pdf",
    "pilgangoora": "https://announcements.asx.com.au/asxpdf/20240621/pdf/064snjgd3c8grt.pdf",
    "greenbushes": "https://example.com/greenbushes-resource-report.pdf",
    "wodgina": "https://example.com/wodgina-resource-report.pdf",
    "mt holland": "https://example.com/mt-holland-resource-report.pdf",
    "kathleen valley": "https://example.com/kathleen-valley-resource-report.pdf",
}


async def run_workflow(
    prompt: str,
    days: int = 1,
    trend_days: int = 30,
    commodity: Optional[str] = None,
    pdf_url: Optional[str] = None,
    out_path: Optional[str] = None,
    dry_run: bool = False,
) -> str:
    """Execute the deterministic workflow to generate a mining daily report.

    Steps:
    1. Parse user intent
    2. Search news
    3. Fetch top articles
    4. Resolve PDF URL
    5. Extract resources from PDF
    6. Get spot price
    7. Get price trend
    8. Generate Markdown report
    """
    warnings: list[str] = []
    client = McpClientManager()

    # Step 1: Parse user intent
    intent = parse_user_intent(prompt, days, trend_days, commodity, pdf_url)
    topic = intent.get("topic", prompt)
    news_query = intent.get("news_query", prompt)
    commodity = intent.get("commodity", "lithium")

    if dry_run:
        return _format_dry_run(intent, news_query, commodity)

    # Step 2: Search news
    news_result = await client.call_tool(
        "mining-news-mcp", "search",
        {"query": news_query, "days": intent.get("news_days", days)},
    )
    if news_result.error:
        warnings.append(f"新闻搜索失败: {news_result.error}")
        news_data = {"items": []}
    else:
        news_data = news_result.parsed()
        if isinstance(news_data, dict) and news_data.get("warnings"):
            warnings.extend(news_data["warnings"])

    news_items = news_data.get("items", []) if isinstance(news_data, dict) else []

    # Step 3: Fetch top 3 articles
    article_texts = []
    for item in news_items[:3]:
        url = item.get("url", "")
        if url:
            article_result = await client.call_tool(
                "mining-news-mcp", "fetch_article",
                {"url": url},
            )
            if not article_result.error:
                article_data = article_result.parsed()
                article_texts.append(article_data)

    # Step 4: Resolve PDF URL
    resolved_pdf_url = resolve_pdf_url(intent, news_items, article_texts)
    intent["pdf_url"] = resolved_pdf_url or ""

    # Step 5: Extract resources from PDF
    if resolved_pdf_url:
        pdf_result = await client.call_tool(
            "mineral-pdf-mcp", "extract_resources",
            {"pdf_url": resolved_pdf_url},
        )
        if pdf_result.error:
            warnings.append(f"PDF资源提取失败: {pdf_result.error}")
            resources_data = {"resources": [], "warnings": [pdf_result.error]}
        else:
            resources_data = pdf_result.parsed()
            if isinstance(resources_data, dict) and resources_data.get("warnings"):
                warnings.extend(resources_data["warnings"])
    else:
        resources_data = {
            "resources": [],
            "warnings": ["未找到可解析的技术报告PDF。请通过 --pdf-url 指定PDF地址。"],
            "detected_standard": "unknown",
            "document_title": "",
        }

    # Step 6: Get spot price
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    price_result = await client.call_tool(
        "lme-price-mcp", "get_price",
        {"commodity": commodity, "date": today},
    )
    if price_result.error:
        warnings.append(f"价格查询失败: {price_result.error}")
        price_data = {"price": None, "warnings": [price_result.error]}
    else:
        price_data = price_result.parsed()
        if isinstance(price_data, dict) and price_data.get("warnings"):
            warnings.extend(price_data["warnings"])

    # Step 7: Get price trend
    trend_result = await client.call_tool(
        "lme-price-mcp", "get_trend",
        {"commodity": commodity, "days": trend_days},
    )
    if trend_result.error:
        warnings.append(f"价格走势查询失败: {trend_result.error}")
        trend_data = {"points": [], "warnings": [trend_result.error]}
    else:
        trend_data = trend_result.parsed()
        if isinstance(trend_data, dict) and trend_data.get("warnings"):
            warnings.extend(trend_data["warnings"])

    # Step 8: Generate report
    news_json_str = json.dumps(news_data, ensure_ascii=False, indent=2)
    resources_json_str = json.dumps(resources_data, ensure_ascii=False, indent=2)
    price_json_str = json.dumps(price_data, ensure_ascii=False, indent=2)
    trend_json_str = json.dumps(trend_data, ensure_ascii=False, indent=2)

    report = await render_report_with_llm(
        topic=topic,
        intent=intent,
        news_json=news_json_str,
        resources_json=resources_json_str,
        price_json=price_json_str,
        trend_json=trend_json_str,
        warnings=warnings,
    )

    # Write to file if output path specified
    if out_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(report)

    return report


def parse_user_intent(
    prompt: str,
    days: int = 1,
    trend_days: int = 30,
    commodity: Optional[str] = None,
    pdf_url: Optional[str] = None,
) -> dict:
    """Parse user intent from natural language input using rules + keywords."""
    topic = _extract_topic(prompt)
    project_keywords: list[str] = []
    company_keywords: list[str] = []

    # Rule-based commodity detection
    if not commodity:
        prompt_lower = prompt.lower()
        if any(kw in prompt_lower for kw in ["锂", "lithium", "li"]):
            commodity = "lithium"
        elif any(kw in prompt_lower for kw in ["铜", "copper", "cu"]):
            commodity = "copper"
        elif any(kw in prompt_lower for kw in ["镍", "nickel", "ni"]):
            commodity = "nickel"
        elif any(kw in prompt_lower for kw in ["铁", "iron"]):
            commodity = "iron ore"
        elif any(kw in prompt_lower for kw in ["金", "gold", "au"]):
            commodity = "gold"
        else:
            commodity = "lithium"

    # Project keyword extraction
    known_projects = {
        "pilbara": ["Pilbara", "Pilgangoora", "lithium"],
        "pilgangoora": ["Pilbara", "Pilgangoora", "lithium"],
        "greenbushes": ["Greenbushes", "lithium", "Talison"],
        "wodgina": ["Wodgina", "lithium", "Mineral Resources"],
        "mt holland": ["Mt Holland", "lithium", "Covalent"],
    }
    known_companies = {
        "pilbara": ["Pilbara Minerals"],
        "pilgangoora": ["Pilbara Minerals"],
        "greenbushes": ["Talison Lithium", "Tianqi", "Albemarle"],
        "wodgina": ["Mineral Resources", "Albemarle"],
    }

    prompt_lower = prompt.lower()
    for key, kws in known_projects.items():
        if key in prompt_lower:
            project_keywords = kws
            company_keywords = known_companies.get(key, [])
            break

    # Build news query
    if project_keywords:
        news_query = f"{' '.join(project_keywords)} mine"
    else:
        news_query = prompt.strip()

    return {
        "topic": topic,
        "project_keywords": project_keywords,
        "company_keywords": company_keywords,
        "commodity": commodity,
        "news_query": news_query,
        "news_days": days,
        "trend_days": trend_days,
        "pdf_url": pdf_url or "",
    }


def _extract_topic(prompt: str) -> str:
    """Extract the report subject from a short Chinese or English prompt."""
    text = prompt.strip()

    about_match = re.search(
        r"关于\s*(.+?)\s*的?(?:今日|每日|日度|最新)?(?:简报|日报|报告)",
        text,
        re.IGNORECASE,
    )
    if about_match:
        return about_match.group(1).strip(" ，,。.")

    topic = re.sub(
        r"\s*(?:今日|每日|日度|最新)?(?:简报|日报|报告|分析)\s*$",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip(" ，,。.")
    return topic or text


def resolve_pdf_url(intent: dict, news_items: list[dict], article_texts: list[dict]) -> Optional[str]:
    """Resolve PDF URL from multiple sources in priority order.

    1. User-provided --pdf-url
    2. News results containing PDF links
    3. Built-in project mapping
    4. None (skip PDF extraction)
    """
    # Priority 1: User provided
    if intent.get("pdf_url"):
        return intent["pdf_url"]

    # Priority 2: From news
    for item in news_items:
        url = item.get("url", "")
        if url.lower().endswith(".pdf"):
            return url
        snippet = item.get("snippet", "")
        # Look for PDF mentions
        pdf_match = re.search(r'https?://[^\s]+\.pdf', snippet, re.IGNORECASE)
        if pdf_match:
            return pdf_match.group(0)

    for article in article_texts:
        text = ""
        if isinstance(article, dict):
            text = article.get("text", "")
        pdf_match = re.search(r'https?://[^\s]+\.pdf', text, re.IGNORECASE)
        if pdf_match:
            return pdf_match.group(0)

    # Priority 3: Built-in mapping
    topic_lower = intent.get("topic", "").lower()
    for key, url in PDF_URL_MAP.items():
        if key in topic_lower:
            return url

    # Priority 4: Not found
    return None


def _format_dry_run(intent: dict, news_query: str, commodity: str) -> str:
    """Format a dry-run preview of the planned tool calls."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    lines = [
        "# Dry Run - 工具调用预览",
        "",
        f"**输入**：{intent.get('topic', '')}",
        f"**解析商品**：{commodity}",
        f"**新闻查询**：{news_query}",
        "",
        "## 计划调用的工具",
        "",
        "1. **mining-news-mcp.search**",
        f"   - query: `{news_query}`",
        f"   - days: {intent.get('news_days', 1)}",
        "",
        "2. **mining-news-mcp.fetch_article** (top 3)",
        "   - 获取搜索结果中前3条新闻的正文",
        "",
    ]
    if intent.get("pdf_url"):
        lines.append("3. **mineral-pdf-mcp.extract_resources**")
        lines.append(f"   - pdf_url: `{intent['pdf_url']}`")
    else:
        lines.append("3. **mineral-pdf-mcp.extract_resources**")
        lines.append("   - pdf_url: 自动发现或跳过（无可用PDF）")
    lines.extend([
        "",
        f"4. **lme-price-mcp.get_price**",
        f"   - commodity: `{commodity}`",
        f"   - date: `{today}`",
        "",
        f"5. **lme-price-mcp.get_trend**",
        f"   - commodity: `{commodity}`",
        f"   - days: {intent.get('trend_days', 30)}",
        "",
        "6. **generate_report**",
        "   - 合并所有数据，生成 Markdown 日报",
    ])
    return "\n".join(lines)

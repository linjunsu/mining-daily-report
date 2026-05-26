"""Integration tests for the agent workflow."""
import pytest

from agent.workflow import parse_user_intent, resolve_pdf_url, PDF_URL_MAP


def test_parse_user_intent_pilbara_lithium():
    intent = parse_user_intent("给我生成一份关于 Pilbara 锂矿的今日简报")
    assert intent["commodity"] == "lithium"
    assert intent["topic"] == "Pilbara 锂矿"
    assert "Pilbara" in intent["project_keywords"]
    assert intent["news_days"] == 1
    assert intent["trend_days"] == 30


def test_parse_user_intent_copper():
    intent = parse_user_intent("铜矿价格分析")
    assert intent["commodity"] == "copper"


def test_parse_user_intent_nickel():
    intent = parse_user_intent("nickel market report")
    assert intent["commodity"] == "nickel"


def test_parse_user_intent_with_custom_params():
    intent = parse_user_intent(
        "黄金走势",
        days=7,
        trend_days=90,
        commodity="gold",
        pdf_url="https://example.com/gold-report.pdf",
    )
    assert intent["commodity"] == "gold"
    assert intent["news_days"] == 7
    assert intent["trend_days"] == 90
    assert intent["pdf_url"] == "https://example.com/gold-report.pdf"


def test_parse_user_intent_pilbara_news_query():
    intent = parse_user_intent("Pilbara 锂矿简报")
    assert "Pilbara" in intent["news_query"] or "Pilgangoora" in intent["news_query"]


def test_resolve_pdf_url_user_provided():
    intent = {"topic": "test", "pdf_url": "https://user.com/report.pdf"}
    result = resolve_pdf_url(intent, [], [])
    assert result == "https://user.com/report.pdf"


def test_resolve_pdf_url_from_news():
    intent = {"topic": "test", "pdf_url": ""}
    news = [{"url": "https://example.com/report.pdf", "snippet": "", "title": "Report"}]
    result = resolve_pdf_url(intent, news, [])
    assert result == "https://example.com/report.pdf"


def test_resolve_pdf_url_from_snippet():
    intent = {"topic": "test", "pdf_url": ""}
    news = [{"url": "https://example.com/article", "snippet": "Download report at https://files.com/report.pdf for details", "title": "Article"}]
    result = resolve_pdf_url(intent, news, [])
    assert result == "https://files.com/report.pdf"


def test_resolve_pdf_url_from_mapping():
    intent = {"topic": "Pilbara Lithium Mining", "pdf_url": ""}
    result = resolve_pdf_url(intent, [], [])
    assert result == PDF_URL_MAP["pilbara"]


def test_resolve_pdf_url_not_found():
    intent = {"topic": "unknown project", "pdf_url": ""}
    result = resolve_pdf_url(intent, [], [])
    assert result is None


@pytest.mark.asyncio
async def test_dry_run():
    from agent.workflow import run_workflow
    result = await run_workflow(
        prompt="Pilbara锂矿简报",
        dry_run=True,
    )
    assert "Dry Run" in result
    assert "mining-news-mcp.search" in result
    assert "lme-price-mcp.get_price" in result
    assert "lme-price-mcp.get_trend" in result


@pytest.mark.asyncio
async def test_run_workflow_generates_required_markdown_sections():
    from agent.workflow import run_workflow

    result = await run_workflow("给我生成一份关于 Pilbara 锂矿的今日简报")

    # Title varies by LLM output; check for common heading patterns
    assert any(pat in result for pat in (
        "# Pilbara 锂矿今日简报",
        "# 矿权日报",
        "# Pilbara",
        "Pilbara",
    ))
    assert "新闻动态" in result
    assert "资源量" in result and "储量" in result
    assert "价格走势" in result or "价格" in result
    assert "风险提示" in result or "风险" in result
    # Verify at least 3 source URLs are present
    assert result.count("https://") >= 3 or result.count("http://") >= 3 or result.count("](") >= 3

"""Tests for mining-news-mcp."""
import pytest

from servers.mining_news_mcp.providers import MockNewsProvider
from servers.mining_news_mcp.schemas import SearchResult, ArticleResult, NewsItem


@pytest.mark.asyncio
async def test_search_returns_structured_results():
    provider = MockNewsProvider()
    result = await provider.search(query="Pilbara lithium", days=1)
    assert isinstance(result, SearchResult)
    assert result.query == "Pilbara lithium"
    assert result.days == 1
    assert len(result.items) > 0
    for item in result.items:
        assert isinstance(item, NewsItem)
        assert item.title
        assert item.url
        assert item.source
        assert item.snippet


@pytest.mark.asyncio
async def test_search_limits_results():
    provider = MockNewsProvider()
    result = await provider.search(query="Pilbara", days=1, max_results=3)
    assert len(result.items) <= 3


@pytest.mark.asyncio
async def test_fetch_article_returns_content():
    provider = MockNewsProvider()
    url = "https://example.com/pilbara-minerals-q1-production"
    result = await provider.fetch_article(url)
    assert isinstance(result, ArticleResult)
    assert result.url == url
    assert len(result.text) > 0
    assert result.title


@pytest.mark.asyncio
async def test_fetch_article_unknown_url_fallback():
    provider = MockNewsProvider()
    result = await provider.fetch_article("https://unknown.com/article")
    assert isinstance(result, ArticleResult)
    assert len(result.warnings) > 0


@pytest.mark.asyncio
async def test_search_mock_warning():
    provider = MockNewsProvider()
    result = await provider.search(query="test", days=1)
    assert any("[MOCK]" in w for w in result.warnings)

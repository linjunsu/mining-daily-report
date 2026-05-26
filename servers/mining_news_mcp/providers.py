"""News providers for mining-news-mcp."""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import httpx
from bs4 import BeautifulSoup

from .schemas import ArticleResult, NewsItem, SearchResult


class BaseNewsProvider:
    """Abstract base for news providers."""

    async def search(self, query: str, days: int, max_results: int = 8) -> SearchResult:
        raise NotImplementedError

    async def fetch_article(self, url: str) -> ArticleResult:
        raise NotImplementedError


class MockNewsProvider(BaseNewsProvider):
    """Mock news provider with realistic Pilbara lithium data."""

    MOCK_NEWS = [
        {
            "title": "Pilbara Minerals Reports Strong Q1 Production Results at Pilgangoora",
            "url": "https://example.com/pilbara-minerals-q1-production",
            "source": "Mining Weekly",
            "published_at": (datetime.now(timezone.utc) - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "snippet": "Pilbara Minerals reported robust production figures for Q1 2026 at its flagship Pilgangoora lithium operation in Western Australia, with spodumene concentrate output exceeding guidance.",
            "relevance_score": 0.95,
        },
        {
            "title": "Lithium Price Recovery Continues as EV Demand Strengthens",
            "url": "https://example.com/lithium-price-recovery-ev-demand",
            "source": "Reuters",
            "published_at": (datetime.now(timezone.utc) - timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "snippet": "Lithium carbonate prices extended their recovery this week, supported by robust electric vehicle sales data from China and Europe. Spodumene concentrate prices also firmed.",
            "relevance_score": 0.88,
        },
        {
            "title": "Pilgangoora Expansion Study Shows 40% Resource Increase Potential",
            "url": "https://example.com/pilgangoora-expansion-study",
            "source": "Australian Mining",
            "published_at": (datetime.now(timezone.utc) - timedelta(hours=18)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "snippet": "A new expansion study at the Pilgangoora lithium-tantalum project indicates potential for a 40% increase in the mineral resource estimate, with updated NI 43-101 technical report expected.",
            "relevance_score": 0.92,
        },
        {
            "title": "Western Australia Approves New Mining Lease for Pilbara Region",
            "url": "https://example.com/wa-approves-mining-lease-pilbara",
            "source": "ABC News",
            "published_at": (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "snippet": "The Western Australian government has approved a new mining lease application in the Pilbara region, paving the way for expanded lithium development in the area.",
            "relevance_score": 0.78,
        },
        {
            "title": "China's Lithium Hydroxide Imports from Australia Reach Record High",
            "url": "https://example.com/china-lithium-hydroxide-imports-record",
            "source": "Fastmarkets",
            "published_at": (datetime.now(timezone.utc) - timedelta(hours=8)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "snippet": "Chinese imports of Australian lithium hydroxide hit a record high in April 2026, reflecting strong downstream demand from battery cathode manufacturers.",
            "relevance_score": 0.75,
        },
    ]

    MOCK_ARTICLES = {
        "https://example.com/pilbara-minerals-q1-production": ArticleResult(
            url="https://example.com/pilbara-minerals-q1-production",
            title="Pilbara Minerals Reports Strong Q1 Production Results at Pilgangoora",
            source="Mining Weekly",
            published_at=(datetime.now(timezone.utc) - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            author="James Mitchell",
            text=(
                "Pilbara Minerals has reported strong production results for the first quarter of 2026 "
                "at its 100%-owned Pilgangoora lithium-tantalum operation in Western Australia's Pilbara region. "
                "Spodumene concentrate production reached 185,000 tonnes, exceeding the company's guidance of 170,000-180,000 tonnes. "
                "The company cited improved plant utilization and higher feed grades as key drivers. "
                "Managing Director Dale Henderson noted that the operation continues to benefit from strong operational performance "
                "and a recovering lithium price environment. The company's offtake agreements with major Asian cathode and battery "
                "manufacturers remain in place, providing stable revenue streams. "
                "Pilbara Minerals also confirmed that the P1000 expansion project is on track, with commissioning expected in Q3 2026."
            ),
            summary_hint="Pilbara Minerals Q1 2026 spodumene production of 185kt exceeded guidance; P1000 expansion on track.",
        ),
        "https://example.com/pilgangoora-expansion-study": ArticleResult(
            url="https://example.com/pilgangoora-expansion-study",
            title="Pilgangoora Expansion Study Shows 40% Resource Increase Potential",
            source="Australian Mining",
            published_at=(datetime.now(timezone.utc) - timedelta(hours=18)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            author="Sarah Chen",
            text=(
                "A new scoping study for the expansion of the Pilgangoora lithium-tantalum project has revealed potential "
                "for a 40% increase in the total mineral resource estimate. The study, conducted by independent consultants, "
                "incorporates recent drilling results from the Central and Eastern pegmatite swarms. "
                "The updated NI 43-101 technical report is expected to be filed within the next month. "
                "Key findings include: Indicated Resources of 123.4 Mt at 1.12% Li2O for 1.38 Mt contained Li2O, "
                "and Inferred Resources of 56.7 Mt at 0.98% Li2O for 0.56 Mt contained Li2O. "
                "The expansion would position Pilgangoora as one of the world's largest hard-rock lithium operations."
            ),
            summary_hint="Pilgangoora expansion could increase mineral resource by 40%; updated NI 43-101 report pending.",
        ),
    }

    async def search(self, query: str, days: int, max_results: int = 8) -> SearchResult:
        query_lower = query.lower()
        matched = []
        for item in self.MOCK_NEWS:
            score = item["relevance_score"]
            if any(kw in item["title"].lower() or kw in item["snippet"].lower()
                   for kw in query_lower.split() if len(kw) > 2):
                score = min(1.0, score + 0.05)
            matched.append({**item, "relevance_score": score})

        matched.sort(key=lambda x: x["relevance_score"], reverse=True)
        matched = matched[:max_results]

        items = [NewsItem(**item) for item in matched]
        return SearchResult(
            query=query,
            days=days,
            items=items,
            warnings=["[MOCK] 当前使用模拟新闻数据，非真实数据源。配置 NEWS_API_KEY 以接入真实新闻。"],
        )

    async def fetch_article(self, url: str) -> ArticleResult:
        if url in self.MOCK_ARTICLES:
            return self.MOCK_ARTICLES[url]

        found = None
        for item in self.MOCK_NEWS:
            if item["url"] == url:
                found = item
                break

        if found:
            return ArticleResult(
                url=url,
                title=found["title"],
                source=found["source"],
                published_at=found["published_at"],
                text=found["snippet"],
                summary_hint=found["snippet"],
                warnings=["[MOCK] URL对应文章不存在于模拟数据中，返回搜索摘要作为fallback。"],
            )

        return ArticleResult(
            url=url,
            title="Unknown Article",
            source="Unknown",
            published_at="",
            text="",
            warnings=["[MOCK] 无法获取该URL的文章内容。"],
        )


class WebNewsProvider(BaseNewsProvider):
    """Real news provider using Tavily Search API + BeautifulSoup for article extraction."""

    TAVILY_BASE = "https://api.tavily.com"

    async def search(self, query: str, days: int, max_results: int = 8) -> SearchResult:
        api_key = os.getenv("NEWS_API_KEY", "")
        provider = os.getenv("NEWS_PROVIDER", "mock")

        if not api_key or provider == "mock":
            mock = MockNewsProvider()
            result = await mock.search(query, days, max_results)
            result.warnings.append("[FALLBACK] 无有效 NEWS_API_KEY，已降级到 mock provider。")
            return result

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    f"{self.TAVILY_BASE}/search",
                    json={
                        "api_key": api_key,
                        "query": query,
                        "search_depth": "basic",
                        "max_results": max(5, max_results),
                        "include_answer": False,
                    },
                    headers={"Content-Type": "application/json"},
                )
                resp.raise_for_status()
                data = resp.json()

            raw_items = data.get("results", [])
            items: list[NewsItem] = []
            for r in raw_items:
                url = r.get("url", "")
                items.append(NewsItem(
                    title=r.get("title", ""),
                    url=url,
                    source=self._extract_source(url),
                    published_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    snippet=r.get("content", ""),
                    relevance_score=round(r.get("score", 0.5), 4),
                ))

            warnings: list[str] = []
            if not items:
                warnings.append("[WARNING] Tavily 搜索未返回结果。")

            return SearchResult(query=query, days=days, items=items, warnings=warnings)

        except httpx.HTTPError as e:
            mock = MockNewsProvider()
            result = await mock.search(query, days, max_results)
            result.warnings.append(f"[FALLBACK] Tavily API 请求失败: {e}，已降级到 mock。")
            return result
        except Exception as e:
            mock = MockNewsProvider()
            result = await mock.search(query, days, max_results)
            result.warnings.append(f"[FALLBACK] Tavily 解析异常: {e}，已降级到 mock。")
            return result

    async def fetch_article(self, url: str) -> ArticleResult:
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.get(
                    url,
                    headers={"User-Agent": "Mozilla/5.0 (compatible; MiningDailyReport/0.2)"},
                    follow_redirects=True,
                )
                resp.raise_for_status()

            soup = BeautifulSoup(resp.text, "lxml")
            title = soup.title.string.strip() if soup.title and soup.title.string else "Unknown"

            for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
                tag.decompose()
            body = soup.find("body")
            text = body.get_text(separator="\n", strip=True) if body else ""
            import re
            text = re.sub(r"\n{3,}", "\n\n", text)
            text = text[:8000]

            return ArticleResult(
                url=url,
                title=title,
                source=self._extract_source(url),
                published_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                text=text,
                summary_hint=text[:300] if text else "",
            )
        except httpx.HTTPError as e:
            mock = MockNewsProvider()
            fallback = await mock.fetch_article(url)
            fallback.warnings.append(f"[FETCH_ERROR] HTTP请求失败: {e}，已降级到mock。")
            return fallback
        except Exception as e:
            mock = MockNewsProvider()
            fallback = await mock.fetch_article(url)
            fallback.warnings.append(f"[FETCH_ERROR] 解析异常: {e}，已降级到mock。")
            return fallback

    @staticmethod
    def _extract_source(url: str) -> str:
        """Extract a human-readable source name from a URL."""
        try:
            from urllib.parse import urlparse
            host = urlparse(url).netloc.lower()
            host = host.removeprefix("www.")
            parts = host.split(".")
            if len(parts) >= 2:
                return parts[-2].title()
            return host
        except Exception:
            return "Web"


def get_news_provider() -> BaseNewsProvider:
    """Factory function to get the configured news provider."""
    provider_name = os.getenv("NEWS_PROVIDER", "mock")
    if provider_name == "mock":
        return MockNewsProvider()
    return WebNewsProvider()

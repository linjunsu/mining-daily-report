"""Data schemas for mining-news-mcp."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class NewsItem(BaseModel):
    title: str
    url: str
    source: str
    published_at: str
    snippet: str
    relevance_score: float = Field(default=0.5, ge=0.0, le=1.0)


class SearchResult(BaseModel):
    query: str
    days: int
    items: list[NewsItem]
    warnings: list[str] = Field(default_factory=list)


class ArticleResult(BaseModel):
    url: str
    title: str
    source: str
    published_at: str
    author: str = ""
    text: str
    summary_hint: str = ""
    warnings: list[str] = Field(default_factory=list)

"""Data schemas for lme-price-mcp."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class PriceResult(BaseModel):
    commodity: str
    date: str
    price: Optional[float] = None
    currency: str = "USD"
    unit: str = "per tonne"
    source: str = "mock"
    source_url: str = ""
    as_of: str = ""
    warnings: list[str] = Field(default_factory=list)


class TrendPoint(BaseModel):
    date: str
    price: float


class TrendResult(BaseModel):
    commodity: str
    days: int
    points: list[TrendPoint] = Field(default_factory=list)
    change_abs: float = 0.0
    change_pct: float = 0.0
    trend_label: str = "stable"
    currency: str = "USD"
    unit: str = "per tonne"
    source: str = "mock"
    source_url: str = ""
    warnings: list[str] = Field(default_factory=list)

"""Data schemas for mineral-pdf-mcp."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class ResourceItem(BaseModel):
    project: str = ""
    category: str = ""
    ore_tonnage: Optional[float] = None
    ore_tonnage_unit: str = "Mt"
    grade: Optional[float] = None
    grade_unit: str = "% Li2O"
    contained: Optional[float] = None
    contained_unit: str = "Mt Li2O"
    page: Optional[int] = None
    confidence: float = 0.5
    source_text: str = ""


class ExtractResult(BaseModel):
    resources: list[ResourceItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    detected_standard: str = "unknown"
    document_title: str = ""

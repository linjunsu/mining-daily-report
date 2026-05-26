"""Tests for mineral-pdf-mcp."""
import pytest

from servers.mineral_pdf_mcp.extractor import MockResourceExtractor, ResourceExtractor
from servers.mineral_pdf_mcp.schemas import ExtractResult, ResourceItem


@pytest.mark.asyncio
async def test_mock_extractor_returns_structured_data():
    extractor = MockResourceExtractor()
    result = await extractor.extract(pdf_url="https://example.com/report.pdf")
    assert isinstance(result, ExtractResult)
    assert result.detected_standard == "NI 43-101"
    assert len(result.resources) > 0


@pytest.mark.asyncio
async def test_mock_extractor_has_indicated_and_inferred():
    extractor = MockResourceExtractor()
    result = await extractor.extract(pdf_url="https://example.com/report.pdf")
    categories = {r.category for r in result.resources}
    assert "Indicated" in categories
    assert "Inferred" in categories


@pytest.mark.asyncio
async def test_mock_extractor_resource_structure():
    extractor = MockResourceExtractor()
    result = await extractor.extract(pdf_url="https://example.com/report.pdf")
    for r in result.resources:
        assert isinstance(r, ResourceItem)
        assert r.category
        assert 0.0 <= r.confidence <= 1.0
        if r.ore_tonnage is not None:
            assert r.ore_tonnage > 0
        if r.grade is not None:
            assert r.grade > 0


@pytest.mark.asyncio
async def test_mock_extractor_has_warning():
    extractor = MockResourceExtractor()
    result = await extractor.extract(pdf_url="https://example.com/report.pdf")
    assert any("[MOCK]" in w for w in result.warnings)


@pytest.mark.asyncio
async def test_extractor_handles_invalid_url():
    extractor = ResourceExtractor()
    result = await extractor.extract(pdf_url="https://invalid.example.com/not-a-real-pdf.pdf")
    assert isinstance(result, ExtractResult)
    assert len(result.resources) == 0
    assert len(result.warnings) > 0


def test_resource_extractor_regex_patterns():
    extractor = ResourceExtractor()
    # Test category detection with real table-like text
    text = "Indicated 123.4 1.12 5.3 0.8 1.38"
    results = extractor._extract_from_page(text, page_num=1)
    assert len(results) >= 1
    r = results[0]
    assert r.category == "Indicated"
    assert r.ore_tonnage == 123.4
    assert r.grade == 1.12


def test_resource_extractor_rejects_non_table_lines():
    extractor = ResourceExtractor()
    # These should NOT be parsed as resource rows
    text = "The indicated amount of lithium is significant for the project"
    results = extractor._extract_from_page(text, page_num=1)
    assert len(results) == 0

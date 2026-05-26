"""Tests for lme-price-mcp."""
import os
import pytest

from servers.lme_price_mcp.providers import MockPriceProvider, MetalPriceProvider
from servers.lme_price_mcp.schemas import PriceResult, TrendResult


@pytest.mark.asyncio
async def test_get_price_returns_structured_result():
    provider = MockPriceProvider()
    result = await provider.get_price(commodity="lithium", date="2026-05-26")
    assert isinstance(result, PriceResult)
    assert result.commodity == "lithium"
    assert result.price is not None
    assert result.price > 0
    assert result.currency == "USD"
    assert result.unit == "per tonne"


@pytest.mark.asyncio
async def test_get_price_unsupported_commodity():
    provider = MockPriceProvider()
    result = await provider.get_price(commodity="unknown_metal", date="2026-05-26")
    assert result.price is None
    assert len(result.warnings) > 0


@pytest.mark.asyncio
async def test_get_trend_returns_correct_structure():
    provider = MockPriceProvider()
    result = await provider.get_trend(commodity="lithium", days=30)
    assert isinstance(result, TrendResult)
    assert len(result.points) == 31  # days + 1 (inclusive)
    assert result.points[0].date != result.points[-1].date
    assert result.trend_label in ("up", "down", "stable")


@pytest.mark.asyncio
async def test_get_trend_calculates_change():
    provider = MockPriceProvider()
    result = await provider.get_trend(commodity="lithium", days=30)
    first_price = result.points[0].price
    last_price = result.points[-1].price
    expected_change = round(last_price - first_price, 2)
    assert result.change_abs == expected_change
    if first_price > 0:
        expected_pct = round((expected_change / first_price) * 100, 2)
        assert result.change_pct == expected_pct


@pytest.mark.asyncio
async def test_commodity_alias_normalization():
    provider = MockPriceProvider()
    # Test various aliases
    for alias in ["lithium", "li"]:
        result = await provider.get_price(commodity=alias, date="2026-05-26")
        assert result.commodity == "lithium"
        assert result.price is not None


@pytest.mark.asyncio
async def test_mock_warning_present():
    provider = MockPriceProvider()
    result = await provider.get_price(commodity="lithium", date="2026-05-26")
    assert any("[MOCK]" in w for w in result.warnings)


class TestMetalPriceProvider:
    """Tests for MetalPriceAPI integration."""

    @pytest.mark.asyncio
    async def test_falls_back_to_mock_when_no_api_key(self, monkeypatch):
        monkeypatch.delenv("PRICE_API_KEY", raising=False)
        provider = MetalPriceProvider()
        result = await provider.get_price("lithium", "2026-05-26")
        assert result.source == "metalpriceapi"
        assert any("PRICE_API_KEY" in w for w in result.warnings)

    @pytest.mark.asyncio
    async def test_falls_back_to_mock_for_trend_no_api_key(self, monkeypatch):
        monkeypatch.delenv("PRICE_API_KEY", raising=False)
        provider = MetalPriceProvider()
        result = await provider.get_trend("lithium", 30)
        assert result.source == "metalpriceapi"
        assert any("PRICE_API_KEY" in w for w in result.warnings)

    @pytest.mark.asyncio
    async def test_unsupported_commodity_returns_error(self):
        provider = MetalPriceProvider()
        result = await provider.get_price("unknown_metal", "2026-05-26")
        assert result.price is None
        assert len(result.warnings) > 0

    def test_symbol_mapping(self):
        provider = MetalPriceProvider()
        assert provider._get_symbol("lithium") == "XLI"
        assert provider._get_symbol("copper") == "XCU"
        assert provider._get_symbol("nickel") == "NI"
        assert provider._get_symbol("gold") == "XAU"
        assert provider._get_symbol("spodumene") == "XLI"  # proxy
        assert provider._get_symbol("platinum") == "XPT"
        assert provider._get_symbol("palladium") == "XPD"
        assert provider._get_symbol("rhodium") == "XRH"
        assert provider._get_symbol("uranium") == "XU"

    def test_troy_vs_avdp_unit(self):
        provider = MetalPriceProvider()
        # Precious metals → troy ounce
        assert provider._get_unit_and_conversion("XAU") == ("per troy ounce", 32150.7)
        assert provider._get_unit_and_conversion("XAG") == ("per troy ounce", 32150.7)
        assert provider._get_unit_and_conversion("XPT") == ("per troy ounce", 32150.7)
        assert provider._get_unit_and_conversion("XPD") == ("per troy ounce", 32150.7)
        # Base metals → avoirdupois ounce
        assert provider._get_unit_and_conversion("XLI") == ("per ounce", 35274.0)
        assert provider._get_unit_and_conversion("XCU") == ("per ounce", 35274.0)
        assert provider._get_unit_and_conversion("NI") == ("per ounce", 35274.0)
        assert provider._get_unit_and_conversion("XRH") == ("per ounce", 35274.0)

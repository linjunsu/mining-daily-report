"""Price providers for lme-price-mcp."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone

import httpx

from .schemas import PriceResult, TrendPoint, TrendResult


class BasePriceProvider:
    """Abstract base for price providers."""

    async def get_price(self, commodity: str, date: str) -> PriceResult:
        raise NotImplementedError

    async def get_trend(self, commodity: str, days: int) -> TrendResult:
        raise NotImplementedError


class MockPriceProvider(BasePriceProvider):
    """Mock price provider with realistic lithium price data."""

    BASE_PRICES = {
        "lithium": 13250.0,
        "lithium carbonate": 14500.0,
        "spodumene": 980.0,
        "copper": 9850.0,
        "nickel": 17200.0,
        "iron ore": 115.0,
        "gold": 2350.0,
        "silver": 31.50,
        "aluminum": 2650.0,
        "lead": 2150.0,
        "zinc": 2950.0,
        "tin": 32000.0,
        "cobalt": 28000.0,
        "platinum": 980.0,
        "palladium": 950.0,
        "rhodium": 4500.0,
        "gallium": 450.0,
        "indium": 280.0,
        "molybdenum": 55000.0,
        "neodymium": 85000.0,
        "tellurium": 65.0,
        "uranium": 72.0,
    }

    SOURCE_URLS = {
        "lithium": "https://example.com/lithium-prices",
        "lithium carbonate": "https://example.com/lithium-carbonate-prices",
        "spodumene": "https://example.com/spodumene-prices",
    }

    def _normalize_commodity(self, commodity: str) -> str:
        commodity_lower = commodity.lower().strip()
        alias_map = {
            "lithium": "lithium",
            "li": "lithium",
            "lithium carbonate": "lithium carbonate",
            "li2co3": "lithium carbonate",
            "spodumene": "spodumene",
            "sc6": "spodumene",
            "copper": "copper",
            "cu": "copper",
            "nickel": "nickel",
            "ni": "nickel",
            "iron ore": "iron ore",
            "gold": "gold",
            "au": "gold",
            "silver": "silver",
            "ag": "silver",
            "aluminum": "aluminum",
            "al": "aluminum",
            "lead": "lead",
            "pb": "lead",
            "zinc": "zinc",
            "zn": "zinc",
            "tin": "tin",
            "sn": "tin",
            "cobalt": "cobalt",
            "co": "cobalt",
            "platinum": "platinum",
            "pt": "platinum",
            "palladium": "palladium",
            "pd": "palladium",
            "rhodium": "rhodium",
            "rh": "rhodium",
            "gallium": "gallium",
            "ga": "gallium",
            "indium": "indium",
            "in": "indium",
            "molybdenum": "molybdenum",
            "mo": "molybdenum",
            "neodymium": "neodymium",
            "nd": "neodymium",
            "tellurium": "tellurium",
            "te": "tellurium",
            "uranium": "uranium",
            "u": "uranium",
        }
        return alias_map.get(commodity_lower, commodity_lower)

    async def get_price(self, commodity: str, date: str) -> PriceResult:
        commodity = self._normalize_commodity(commodity)
        base_price = self.BASE_PRICES.get(commodity)

        if base_price is None:
            supported = ", ".join(self.BASE_PRICES.keys())
            return PriceResult(
                commodity=commodity,
                date=date,
                price=None,
                currency="USD",
                unit="per tonne",
                source="mock",
                warnings=[f"不支持的商品 '{commodity}'。支持的商品: {supported}"],
            )

        try:
            target_date = datetime.strptime(date, "%Y-%m-%d")
            days_offset = (target_date - datetime(2026, 1, 1)).days
            variation = (days_offset % 30 - 15) * 0.001 * base_price
            price = round(base_price + variation, 2)
        except ValueError:
            price = base_price

        return PriceResult(
            commodity=commodity,
            date=date,
            price=price,
            currency="USD",
            unit="per tonne",
            source="mock",
            source_url=self.SOURCE_URLS.get(commodity, "https://example.com/prices"),
            as_of=f"{date}T00:00:00Z",
            warnings=["[MOCK] 当前使用模拟价格数据，非真实行情。配置 PRICE_PROVIDER 以接入实时数据。"],
        )

    async def get_trend(self, commodity: str, days: int) -> TrendResult:
        commodity = self._normalize_commodity(commodity)
        base_price = self.BASE_PRICES.get(commodity)

        if base_price is None:
            supported = ", ".join(self.BASE_PRICES.keys())
            return TrendResult(
                commodity=commodity,
                days=days,
                points=[],
                source="mock",
                warnings=[f"不支持的商品 '{commodity}'。支持的商品: {supported}"],
            )

        today = datetime.now(timezone.utc)
        points: list[TrendPoint] = []

        for i in range(days, -1, -1):
            d = today - timedelta(days=i)
            date_str = d.strftime("%Y-%m-%d")
            trend_factor = 1.0 + (i / days) * 0.03
            noise = (hash(f"{commodity}{date_str}") % 100 - 50) / 10000 * base_price
            price = round(base_price * trend_factor + noise, 2)
            points.append(TrendPoint(date=date_str, price=price))

        first_price = points[0].price
        last_price = points[-1].price
        change_abs = round(last_price - first_price, 2)
        change_pct = round((change_abs / first_price) * 100, 2) if first_price > 0 else 0.0

        if change_pct > 0.5:
            trend_label = "up"
        elif change_pct < -0.5:
            trend_label = "down"
        else:
            trend_label = "stable"

        return TrendResult(
            commodity=commodity,
            days=days,
            points=points,
            change_abs=change_abs,
            change_pct=change_pct,
            trend_label=trend_label,
            currency="USD",
            unit="per tonne",
            source="mock",
            source_url=self.SOURCE_URLS.get(commodity, "https://example.com/prices"),
            warnings=["[MOCK] 当前使用模拟价格走势数据。"],
        )


class MetalPriceProvider(BasePriceProvider):
    """Real price provider using MetalPriceAPI (https://metalpriceapi.com)."""

    SYMBOL_MAP = {
        "lithium": "XLI",
        "copper": "XCU",
        "nickel": "NI",
        "gold": "XAU",
        "silver": "XAG",
        "aluminum": "ALU",
        "lead": "XPB",
        "zinc": "ZNC",
        "tin": "XSN",
        "iron ore": "IRON",
        "cobalt": "XCO",
        "platinum": "XPT",
        "palladium": "XPD",
        "rhodium": "XRH",
        "gallium": "XGA",
        "indium": "XIN",
        "molybdenum": "XMO",
        "neodymium": "XND",
        "tellurium": "XTE",
        "uranium": "XU",
        "lithium carbonate": "XLI",
        "spodumene": "XLI",
    }

    _TROY_OUNCE_SYMBOLS = frozenset({"XAU", "XAG", "XPT", "XPD"})
    TROY_OZ_PER_TONNE = 32150.7
    AVDP_OZ_PER_TONNE = 35274.0

    def __init__(self):
        self.api_key = os.getenv("PRICE_API_KEY", "")
        self.base_url = (os.getenv("PRICE_API_BASE_URL", "") or "https://api.metalpriceapi.com/v1").rstrip("/")

    def _get_symbol(self, commodity: str) -> str | None:
        mock = MockPriceProvider()
        normalized = mock._normalize_commodity(commodity)
        return self.SYMBOL_MAP.get(normalized)

    def _get_unit_and_conversion(self, symbol: str) -> tuple[str, float]:
        if symbol in self._TROY_OUNCE_SYMBOLS:
            return "per troy ounce", self.TROY_OZ_PER_TONNE
        return "per ounce", self.AVDP_OZ_PER_TONNE

    async def get_price(self, commodity: str, date: str) -> PriceResult:
        symbol = self._get_symbol(commodity)
        if not symbol:
            return PriceResult(
                commodity=commodity, date=date, price=None, currency="USD",
                unit="per ounce", source="metalpriceapi",
                warnings=[f"MetalPriceAPI 不支持商品 '{commodity}'。"],
            )

        if not self.api_key:
            return await self._fallback_mock(commodity, date, "未配置 PRICE_API_KEY")

        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                if date == today:
                    url = f"{self.base_url}/latest"
                    params = {"api_key": self.api_key, "base": "USD", "symbols": symbol}
                else:
                    url = f"{self.base_url}/{date}"
                    params = {"api_key": self.api_key, "base": "USD", "symbols": symbol}

                resp = await client.get(url, params=params)
                resp.raise_for_status()
                data = resp.json()

            if not data.get("success", False):
                error_msg = data.get("message", "Unknown error")
                return await self._fallback_mock(commodity, date, f"API 返回错误: {error_msg}")

            rate = data.get("rates", {}).get(symbol)
            if rate is None:
                return await self._fallback_mock(commodity, date, f"API 未返回 {symbol} 的价格")

            unit_label, oz_per_tonne = self._get_unit_and_conversion(symbol)
            price_per_oz = float(rate)
            price_per_tonne = round(price_per_oz * oz_per_tonne, 2)

            return PriceResult(
                commodity=commodity,
                date=date,
                price=price_per_oz,
                currency="USD",
                unit=unit_label,
                source="metalpriceapi",
                source_url=f"{self.base_url}/latest?base=USD&symbols={symbol}",
                as_of=data.get("date", f"{date}T00:00:00Z"),
                warnings=[],
            )

        except httpx.HTTPError as e:
            return await self._fallback_mock(commodity, date, f"API 请求失败: {e}")
        except Exception as e:
            return await self._fallback_mock(commodity, date, f"解析异常: {e}")

    async def get_trend(self, commodity: str, days: int) -> TrendResult:
        symbol = self._get_symbol(commodity)
        if not symbol:
            return TrendResult(
                commodity=commodity, days=days, points=[], source="metalpriceapi",
                warnings=[f"MetalPriceAPI 不支持商品 '{commodity}'。"],
            )

        if not self.api_key:
            mock = MockPriceProvider()
            result = await mock.get_trend(commodity, days)
            result.source = "metalpriceapi"
            result.warnings.append("[FALLBACK] 未配置 PRICE_API_KEY，降级到 mock。")
            return result

        today = datetime.now(timezone.utc)
        end_date = today.strftime("%Y-%m-%d")
        start_date = (today - timedelta(days=days)).strftime("%Y-%m-%d")

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                url = f"{self.base_url}/timeframe"
                params = {
                    "api_key": self.api_key,
                    "base": "USD",
                    "symbols": symbol,
                    "start_date": start_date,
                    "end_date": end_date,
                }
                resp = await client.get(url, params=params)
                resp.raise_for_status()
                data = resp.json()

            if not data.get("success", False):
                mock = MockPriceProvider()
                result = await mock.get_trend(commodity, days)
                result.source = "metalpriceapi"
                result.warnings.append(f"[FALLBACK] API 返回错误: {data.get('message', 'Unknown')}")
                return result

            rates: dict = data.get("rates", {})
            points: list[TrendPoint] = []
            for date_str in sorted(rates.keys()):
                day_data = rates[date_str]
                if isinstance(day_data, dict):
                    rate = day_data.get(symbol)
                else:
                    rate = day_data
                if rate is not None:
                    points.append(TrendPoint(date=date_str, price=round(float(rate), 4)))

            if not points:
                mock = MockPriceProvider()
                result = await mock.get_trend(commodity, days)
                result.source = "metalpriceapi"
                result.warnings.append("[FALLBACK] API 返回空走势数据，降级到 mock。")
                return result

            first_price = points[0].price
            last_price = points[-1].price
            change_abs = round(last_price - first_price, 4)
            change_pct = round((change_abs / first_price) * 100, 2) if first_price > 0 else 0.0

            if change_pct > 0.5:
                trend_label = "up"
            elif change_pct < -0.5:
                trend_label = "down"
            else:
                trend_label = "stable"

            unit_label, _ = self._get_unit_and_conversion(symbol)
            return TrendResult(
                commodity=commodity,
                days=days,
                points=points,
                change_abs=change_abs,
                change_pct=change_pct,
                trend_label=trend_label,
                currency="USD",
                unit=unit_label,
                source="metalpriceapi",
                source_url=f"{self.base_url}/timeframe?base=USD&symbols={symbol}",
                warnings=[],
            )

        except httpx.HTTPError as e:
            mock = MockPriceProvider()
            result = await mock.get_trend(commodity, days)
            result.source = "metalpriceapi"
            result.warnings.append(f"[FALLBACK] API 请求失败: {e}")
            return result
        except Exception as e:
            mock = MockPriceProvider()
            result = await mock.get_trend(commodity, days)
            result.source = "metalpriceapi"
            result.warnings.append(f"[FALLBACK] 解析异常: {e}")
            return result

    async def _fallback_mock(self, commodity: str, date: str, reason: str) -> PriceResult:
        mock = MockPriceProvider()
        result = await mock.get_price(commodity, date)
        result.source = "metalpriceapi"
        result.warnings.insert(0, f"[FALLBACK] {reason}，已降级到 mock。")
        return result


class SinaFuturesPriceProvider(BasePriceProvider):
    """Lithium carbonate futures price provider using Sina Finance API.

    Data source: Guangzhou Futures Exchange (GFEX) via Sina Finance.
    Prices are in RMB/tonne and converted to USD/tonne using CNH/USD rate.
    """

    SINA_KLINE_URL = (
        "https://stock.finance.sina.com.cn/futures/api/jsonp.php"
        "/var%20data=/InnerFuturesNewService.getDailyKLine"
    )

    _LITHIUM_COMMODITIES = frozenset({"lithium", "lithium carbonate", "li2co3", "spodumene", "sc6"})

    def _normalize_commodity(self, commodity: str) -> str:
        commodity_lower = commodity.lower().strip()
        alias_map = {
            "lithium": "lithium",
            "li": "lithium",
            "lithium carbonate": "lithium",
            "li2co3": "lithium",
            "spodumene": "lithium",
            "sc6": "lithium",
        }
        return alias_map.get(commodity_lower, commodity_lower)

    def supports(self, commodity: str) -> bool:
        return self._normalize_commodity(commodity) in self._LITHIUM_COMMODITIES

    async def _get_usdcnh_rate(self) -> float:
        """Get USD/CNH exchange rate for RMB-to-USD conversion."""
        api_key = os.getenv("PRICE_API_KEY", "")
        if not api_key:
            return 7.25
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                url = "https://api.metalpriceapi.com/v1/latest"
                params = {"api_key": api_key, "base": "USD", "symbols": "CNH"}
                resp = await client.get(url, params=params)
                data = resp.json()
                if data.get("success"):
                    rate = data.get("rates", {}).get("CNH")
                    if rate is not None:
                        return float(rate)
        except Exception:
            pass
        return 7.25

    async def _fetch_kline_data(self) -> tuple[list[dict], str]:
        """Fetch daily K-line data for the active lithium carbonate contract."""
        today = datetime.now(timezone.utc)
        candidates = []
        for offset in range(4):
            m = today.month + offset
            y = today.year + (m - 1) // 12
            m = ((m - 1) % 12) + 1
            candidates.append(f"lc{y % 100:02d}{m:02d}")

        best_data: list[dict] = []
        best_symbol = "lc2606"

        async with httpx.AsyncClient(timeout=15.0) as client:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Referer": "https://finance.sina.com.cn/",
            }
            for symbol in candidates:
                try:
                    resp = await client.get(
                        self.SINA_KLINE_URL,
                        params={"symbol": symbol},
                        headers=headers,
                    )
                    text = resp.text
                    match = re.search(r"var data=\((.*?)\);", text, re.DOTALL)
                    if not match:
                        continue
                    raw = json.loads(match.group(1))
                    if isinstance(raw, list) and len(raw) > 0:
                        latest_date = raw[-1].get("d", "")
                        if not best_data or latest_date > best_data[-1].get("d", ""):
                            best_data = raw
                            best_symbol = symbol
                except Exception:
                    continue

        return best_data, best_symbol

    async def get_price(self, commodity: str, date: str) -> PriceResult:
        if not self.supports(commodity):
            return PriceResult(
                commodity=commodity, date=date, price=None, currency="USD",
                unit="per tonne", source="sina",
                warnings=[f"SinaFutures 不支持商品 '{commodity}'。"],
            )

        try:
            kline_data, contract = await self._fetch_kline_data()
            if not kline_data:
                return await self._fallback_mock(commodity, date, "新浪期货K线数据为空")

            latest = kline_data[-1]
            for point in kline_data:
                if point["d"] == date:
                    latest = point
                    break

            price_rmb = float(latest["c"])
            rate = await self._get_usdcnh_rate()
            price_usd = round(price_rmb / rate, 2)

            return PriceResult(
                commodity=commodity,
                date=latest["d"],
                price=price_usd,
                currency="USD",
                unit="per tonne",
                source="sina_gfex",
                source_url=f"https://finance.sina.com.cn/futures/quotes/{contract}.shtml",
                as_of=f'{latest["d"]}T15:00:00+08:00',
                warnings=[],
            )
        except Exception as e:
            return await self._fallback_mock(commodity, date, f"新浪期货数据异常: {e}")

    async def get_trend(self, commodity: str, days: int) -> TrendResult:
        if not self.supports(commodity):
            return TrendResult(
                commodity=commodity, days=days, points=[], source="sina",
                warnings=[f"SinaFutures 不支持商品 '{commodity}'。"],
            )

        try:
            kline_data, contract = await self._fetch_kline_data()
            if not kline_data:
                mock = MockPriceProvider()
                result = await mock.get_trend(commodity, days)
                result.source = "sina_gfex"
                result.warnings.append("[FALLBACK] 新浪期货K线数据为空，降级到 mock。")
                return result

            recent = kline_data[-days:] if len(kline_data) > days else kline_data
            rate = await self._get_usdcnh_rate()

            points: list[TrendPoint] = []
            for p in recent:
                price_usd = round(float(p["c"]) / rate, 2)
                points.append(TrendPoint(date=p["d"], price=price_usd))

            if len(points) < 2:
                return TrendResult(
                    commodity=commodity, days=days, points=points,
                    source="sina_gfex",
                    source_url=f"https://finance.sina.com.cn/futures/quotes/{contract}.shtml",
                    warnings=["[WARNING] 走势数据点不足。"],
                )

            first_price = points[0].price
            last_price = points[-1].price
            change_abs = round(last_price - first_price, 2)
            change_pct = round((change_abs / first_price) * 100, 2) if first_price > 0 else 0.0

            if change_pct > 0.5:
                trend_label = "up"
            elif change_pct < -0.5:
                trend_label = "down"
            else:
                trend_label = "stable"

            return TrendResult(
                commodity=commodity,
                days=days,
                points=points,
                change_abs=change_abs,
                change_pct=change_pct,
                trend_label=trend_label,
                currency="USD",
                unit="per tonne",
                source="sina_gfex",
                source_url=f"https://finance.sina.com.cn/futures/quotes/{contract}.shtml",
                warnings=[],
            )
        except Exception as e:
            mock = MockPriceProvider()
            result = await mock.get_trend(commodity, days)
            result.source = "sina_gfex"
            result.warnings.append(f"[FALLBACK] 新浪期货数据异常: {e}，降级到 mock。")
            return result

    async def _fallback_mock(self, commodity: str, date: str, reason: str) -> PriceResult:
        mock = MockPriceProvider()
        result = await mock.get_price(commodity, date)
        result.source = "sina_gfex"
        result.warnings.insert(0, f"[FALLBACK] {reason}，已降级到 mock。")
        return result


class HybridPriceProvider(BasePriceProvider):
    """Hybrid provider that routes to the best available source per commodity.

    - Lithium / lithium carbonate / spodumene → SinaFuturesPriceProvider (GFEX futures)
    - All other commodities → MetalPriceProvider (MetalPriceAPI)
    """

    def __init__(self):
        self._sina = SinaFuturesPriceProvider()
        self._metal = MetalPriceProvider()
        self._mock = MockPriceProvider()

    def _route(self, commodity: str) -> BasePriceProvider:
        """Choose the best provider for this commodity."""
        if self._sina.supports(commodity):
            return self._sina
        api_key = os.getenv("PRICE_API_KEY", "")
        if api_key:
            return self._metal
        return self._mock

    async def get_price(self, commodity: str, date: str) -> PriceResult:
        provider = self._route(commodity)
        return await provider.get_price(commodity, date)

    async def get_trend(self, commodity: str, days: int) -> TrendResult:
        provider = self._route(commodity)
        return await provider.get_trend(commodity, days)


def get_price_provider() -> BasePriceProvider:
    """Factory function to get the configured price provider.

    Returns a HybridPriceProvider that:
    - Uses Sina Futures for lithium / lithium carbonate / spodumene
    - Uses MetalPriceAPI for all other commodities
    - Falls back to MockPriceProvider when no API key is configured
    """
    provider_name = os.getenv("PRICE_PROVIDER", "mock")
    if provider_name == "mock":
        return MockPriceProvider()
    return HybridPriceProvider()

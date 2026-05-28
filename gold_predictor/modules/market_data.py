from __future__ import annotations

import csv
import json
import logging
import math
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

LOGGER = logging.getLogger(__name__)


SYMBOLS = {
    "gold": "GC=F",
    "dollar_index": "DX-Y.NYB",
    "treasury_10y": "^TNX",
    "crude_oil": "CL=F",
    "silver": "SI=F",
}

FX_SYMBOL = "CNY=X"
TROY_OUNCE_GRAMS = 31.1034768


@dataclass(frozen=True)
class PricePoint:
    date: str
    close: float


@dataclass(frozen=True)
class MacroSnapshot:
    dollar_index: float | None
    dollar_5d_change_pct: float | None
    treasury_10y: float | None
    treasury_5d_change_pct: float | None
    crude_oil: float | None
    crude_5d_change_pct: float | None
    silver: float | None
    silver_5d_change_pct: float | None
    gold_silver_ratio: float | None
    cpi_latest: float | None
    cpi_yoy_pct: float | None
    data_notes: list[str]


@dataclass(frozen=True)
class MarketSnapshot:
    gold_price: float
    gold_price_cny_per_gram: float | None
    usd_cny: float | None
    gold_5d_change_pct: float
    gold_history: list[PricePoint]
    gold_minute_history: list[PricePoint]
    macro: MacroSnapshot
    source_notes: list[str]


class MarketDataClient:
    """Fetches market and macro data from public endpoints, with fallback values."""

    def __init__(self, timeout: int = 10):
        self.timeout = timeout

    def fetch_all(self) -> MarketSnapshot:
        notes: list[str] = []
        histories: dict[str, list[PricePoint]] = {}

        for name, symbol in SYMBOLS.items():
            history = self._fetch_yahoo_chart(symbol, range_days="1y", interval="1d")
            if history:
                histories[name] = history
            else:
                notes.append(f"Yahoo Finance chart data unavailable for {name} ({symbol}); used fallback sample.")
                histories[name] = self._fallback_history(name)

        cpi_latest, cpi_yoy, cpi_note = self._fetch_fred_cpi()
        macro_notes = [cpi_note] if cpi_note else []

        gold_minute_fallback = False
        gold_minute_history = self._fetch_yahoo_chart(SYMBOLS["gold"], range_days="1d", interval="1m")
        if not gold_minute_history:
            notes.append("Yahoo Finance 1-minute gold data unavailable; used fallback minute sample.")
            gold_minute_history = self._fallback_minute_history("gold")
            gold_minute_fallback = True

        usd_cny_history = self._fetch_yahoo_chart(FX_SYMBOL, range_days="1d", interval="1m")
        if not usd_cny_history:
            notes.append("Yahoo Finance USD/CNY data unavailable; used fallback exchange-rate sample.")
            usd_cny_history = self._fallback_minute_history("usd_cny")

        gold_history = histories["gold"]
        if gold_minute_fallback:
            gold_minute_history = self._align_history_level(gold_minute_history, self._last_close(gold_history))
        live_gold_price = self._last_close(gold_minute_history) or self._last_close(gold_history) or 0.0
        usd_cny = self._last_close(usd_cny_history)
        gold_price_cny_per_gram = self._gold_cny_per_gram(live_gold_price, usd_cny)
        macro = MacroSnapshot(
            dollar_index=self._last_close(histories["dollar_index"]),
            dollar_5d_change_pct=self._change_pct(histories["dollar_index"], 5),
            treasury_10y=self._last_close(histories["treasury_10y"]),
            treasury_5d_change_pct=self._change_pct(histories["treasury_10y"], 5),
            crude_oil=self._last_close(histories["crude_oil"]),
            crude_5d_change_pct=self._change_pct(histories["crude_oil"], 5),
            silver=self._last_close(histories["silver"]),
            silver_5d_change_pct=self._change_pct(histories["silver"], 5),
            gold_silver_ratio=self._ratio(self._last_close(gold_history), self._last_close(histories["silver"])),
            cpi_latest=cpi_latest,
            cpi_yoy_pct=cpi_yoy,
            data_notes=macro_notes,
        )

        return MarketSnapshot(
            gold_price=live_gold_price,
            gold_price_cny_per_gram=gold_price_cny_per_gram,
            usd_cny=usd_cny,
            gold_5d_change_pct=self._change_pct(gold_history, 5) or 0.0,
            gold_history=gold_history,
            gold_minute_history=gold_minute_history,
            macro=macro,
            source_notes=notes,
        )

    def _fetch_yahoo_chart(self, symbol: str, range_days: str = "6mo", interval: str = "1d") -> list[PricePoint]:
        encoded = urllib.parse.quote(symbol)
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded}?range={range_days}&interval={interval}"
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 gold-research-bot/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            result = payload["chart"]["result"][0]
            timestamps = result.get("timestamp", [])
            closes = result["indicators"]["quote"][0].get("close", [])
            points: list[PricePoint] = []
            for ts, close in zip(timestamps, closes):
                if close is None or not math.isfinite(float(close)):
                    continue
                date_format = "%Y-%m-%dT%H:%M:%SZ" if interval.endswith("m") else "%Y-%m-%d"
                date = datetime.fromtimestamp(ts, tz=timezone.utc).strftime(date_format)
                points.append(PricePoint(date=date, close=float(close)))
            return points
        except Exception as exc:
            LOGGER.warning("Yahoo chart fetch failed for %s: %s", symbol, exc)
            return []

    def _fetch_fred_cpi(self) -> tuple[float | None, float | None, str | None]:
        url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=CPIAUCSL"
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 gold-research-bot/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                text = response.read().decode("utf-8")
            rows = [row for row in csv.DictReader(text.splitlines()) if row.get("CPIAUCSL") not in (None, ".")]
            if len(rows) < 13:
                return None, None, "FRED CPI history too short."
            latest = float(rows[-1]["CPIAUCSL"])
            year_ago = float(rows[-13]["CPIAUCSL"])
            yoy = (latest / year_ago - 1.0) * 100.0
            return latest, yoy, None
        except Exception as exc:
            LOGGER.warning("FRED CPI fetch failed: %s", exc)
            return 314.0, 3.1, "FRED CPI unavailable; used fallback CPI sample."

    def _fallback_history(self, name: str) -> list[PricePoint]:
        profiles = {
            "gold": (2320.0, 0.65),
            "dollar_index": (104.0, 0.05),
            "treasury_10y": (4.35, 0.01),
            "crude_oil": (78.0, 0.10),
            "silver": (29.0, 0.03),
        }
        base, step = profiles.get(name, (100.0, 0.1))
        today = datetime.now(timezone.utc).date()
        points: list[PricePoint] = []
        for i in range(365):
            date = today - timedelta(days=364 - i)
            seasonal = math.sin(i / 7.0) * step * 8
            trend = i * step
            points.append(PricePoint(date=date.isoformat(), close=round(base + trend + seasonal, 4)))
        return points

    def _fallback_minute_history(self, name: str) -> list[PricePoint]:
        profiles = {
            "gold": (2400.0, 0.09),
            "usd_cny": (7.22, 0.00008),
        }
        base, step = profiles.get(name, (100.0, 0.01))
        now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        points: list[PricePoint] = []
        for i in range(360):
            moment = now - timedelta(minutes=359 - i)
            seasonal = math.sin(i / 11.0) * step * 8
            drift = math.sin(i / 97.0) * step * 16
            points.append(PricePoint(date=moment.strftime("%Y-%m-%dT%H:%M:%SZ"), close=round(base + seasonal + drift, 5)))
        return points

    def _align_history_level(self, history: list[PricePoint], target_last: float | None) -> list[PricePoint]:
        if not history or target_last is None:
            return history
        current_last = history[-1].close
        if current_last == 0:
            return history
        ratio = target_last / current_last
        return [PricePoint(date=point.date, close=round(point.close * ratio, 5)) for point in history]

    @staticmethod
    def _last_close(history: list[PricePoint]) -> float | None:
        return history[-1].close if history else None

    @staticmethod
    def _change_pct(history: list[PricePoint], periods: int) -> float | None:
        if len(history) <= periods:
            return None
        old = history[-periods - 1].close
        new = history[-1].close
        if old == 0:
            return None
        return (new / old - 1.0) * 100.0

    @staticmethod
    def _gold_cny_per_gram(gold_usd_per_oz: float | None, usd_cny: float | None) -> float | None:
        if gold_usd_per_oz is None or usd_cny is None:
            return None
        return gold_usd_per_oz * usd_cny / TROY_OUNCE_GRAMS

    @staticmethod
    def _ratio(numerator: float | None, denominator: float | None) -> float | None:
        if numerator is None or denominator in (None, 0):
            return None
        return numerator / denominator

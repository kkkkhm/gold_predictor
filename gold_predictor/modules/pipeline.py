from __future__ import annotations

import random
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean, pstdev

from modules.market_data import TROY_OUNCE_GRAMS, MarketDataClient, MarketSnapshot
from modules.news_collector import NewsCollector, NewsItem
from modules.predictor import GoldTrendPredictor, PredictionResult
from modules.report_generator import ReportGenerator
from modules.sentiment_analyzer import SentimentAnalyzer, SentimentResult
from modules.technical_indicators import TechnicalAnalyzer, TechnicalSignal


def run_prediction(output_path: str | None = None) -> dict:
    """Run the complete pipeline and return both objects and web-ready data."""
    news_collector = NewsCollector()
    market_client = MarketDataClient()
    sentiment_analyzer = SentimentAnalyzer()
    technical_analyzer = TechnicalAnalyzer()
    predictor = GoldTrendPredictor()
    report_generator = ReportGenerator()

    news_items = news_collector.collect()
    market = market_client.fetch_all()
    sentiment = sentiment_analyzer.analyze(news_items)
    technical = technical_analyzer.analyze(market.gold_history)
    prediction = predictor.predict(
        technical=technical,
        sentiment=sentiment,
        macro=market.macro,
        market=market,
    )
    projection = build_projection(market, prediction, technical)

    report = report_generator.generate(
        market=market,
        technical=technical,
        sentiment=sentiment,
        prediction=prediction,
        news_items=news_items,
        projection=projection,
    )

    if output_path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(report, encoding="utf-8")

    return {
        "report": report,
        "market": market,
        "technical": technical,
        "sentiment": sentiment,
        "prediction": prediction,
        "news_items": news_items,
        "projection": projection,
        "web": build_web_payload(market, technical, sentiment, prediction, news_items, projection, report),
    }


def build_projection(
    market: MarketSnapshot,
    prediction: PredictionResult,
    technical: TechnicalSignal,
    days: int = 14,
    simulations: int = 1000,
) -> list[dict]:
    """Create a 14-day Monte Carlo price band using trend plus volatility."""
    current_price = market.gold_price
    if current_price <= 0:
        return []

    closes = [point.close for point in market.gold_history if point.close > 0]
    returns = _daily_returns(closes[-61:])
    return_mean = mean(returns) if returns else 0.0
    return_std = pstdev(returns) if len(returns) > 1 else 0.008
    return_std = max(0.0035, min(0.04, return_std))

    trend_term = _trend_term(prediction.score, technical, return_mean, days)
    atr_pct = (technical.atr_14 / current_price) if technical.atr_14 and current_price else return_std
    daily_sigma = max(return_std * 0.65, atr_pct * 0.38, 0.0025)
    support = technical.support_60d or technical.support or min(closes[-60:] or [current_price])
    resistance = technical.resistance_60d or technical.resistance or max(closes[-60:] or [current_price])

    rng = random.Random(_projection_seed(market, prediction))
    paths: list[list[float]] = []
    for _ in range(simulations):
        price = current_price
        path = [price]
        for day in range(1, days + 1):
            shock = rng.gauss(trend_term, daily_sigma)
            shock = _constrain_daily_return(shock, atr_pct)
            price = price * (1.0 + shock)
            price = _apply_support_resistance(price, support, resistance, rng, day, days)
            path.append(max(price, current_price * 0.65))
        paths.append(path)

    start = datetime.now().date()
    rows: list[dict] = []

    for day in range(days + 1):
        progress = day / days
        samples = sorted(path[day] for path in paths)
        p25 = _percentile(samples, 0.25)
        p50 = _percentile(samples, 0.50)
        p75 = _percentile(samples, 0.75)
        day_confidence = _projection_confidence(prediction.confidence, prediction.score, progress)
        row = {
            "date": (start + timedelta(days=day)).isoformat(),
            "expected": round(p50, 2),
            "lower": round(p25, 2),
            "upper": round(p75, 2),
            "p25": round(p25, 2),
            "p50": round(p50, 2),
            "p75": round(p75, 2),
            "confidence": day_confidence,
        }
        if market.usd_cny:
            row["expected_cny_per_gram"] = round(p50 * market.usd_cny / TROY_OUNCE_GRAMS, 2)
            row["lower_cny_per_gram"] = round(p25 * market.usd_cny / TROY_OUNCE_GRAMS, 2)
            row["upper_cny_per_gram"] = round(p75 * market.usd_cny / TROY_OUNCE_GRAMS, 2)
        rows.append(row)
    return rows


def build_web_payload(
    market: MarketSnapshot,
    technical: TechnicalSignal,
    sentiment: SentimentResult,
    prediction: PredictionResult,
    news_items: list[NewsItem],
    projection: list[dict],
    report: str,
) -> dict:
    """Convert dataclasses into a JSON payload for the website."""
    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "market": asdict(market),
        "technical": asdict(technical),
        "sentiment": asdict(sentiment),
        "prediction": asdict(prediction),
        "news_items": [asdict(item) for item in news_items[:20]],
        "projection": projection,
        "history_ranges": build_history_ranges(market),
        "refresh_interval_seconds": 300,
        "projection_step": "1d",
        "projection_horizon_days": 14,
        "projection_model": "monte_carlo_1000_paths_narrow_p25_p50_p75",
        "schema_version": "two_week_monte_carlo_v2",
        "report": report,
        "disclaimer": "本系统仅用于研究和辅助判断，不构成任何投资建议。",
    }


def build_history_ranges(market: MarketSnapshot) -> dict:
    """Expose selectable chart histories. Realtime is minute-based; other ranges are daily."""
    daily_fallback = any("unavailable for gold" in note for note in market.source_notes)
    minute_fallback = any("1-minute gold data unavailable" in note for note in market.source_notes)
    daily_points = [] if daily_fallback else [asdict(point) for point in market.gold_history]
    minute_points = [] if minute_fallback else [asdict(point) for point in market.gold_minute_history]
    return {
        "realtime": {
            "label": "实时",
            "step": "1m",
            "points": minute_points[-360:],
            "is_fallback": minute_fallback,
        },
        "month": {
            "label": "近1月",
            "step": "1d",
            "points": daily_points[-30:],
            "is_fallback": daily_fallback,
        },
        "sixty_day": {
            "label": "近60天",
            "step": "1d",
            "points": daily_points[-60:],
            "is_fallback": daily_fallback,
        },
        "three_month": {
            "label": "近3月",
            "step": "1d",
            "points": daily_points[-90:],
            "is_fallback": daily_fallback,
        },
        "half_year": {
            "label": "近半年",
            "step": "1d",
            "points": daily_points[-180:],
            "is_fallback": daily_fallback,
        },
        "year": {
            "label": "近1年",
            "step": "1d",
            "points": daily_points[-365:],
            "is_fallback": daily_fallback,
        },
    }


def _recent_return_volatility(values: list[float]) -> float:
    if len(values) < 3:
        return 0.004
    returns: list[float] = []
    for previous, current in zip(values, values[1:]):
        if previous:
            returns.append((current / previous) - 1.0)
    if not returns:
        return 0.004
    average = sum(returns) / len(returns)
    variance = sum((value - average) ** 2 for value in returns) / len(returns)
    return max(0.00035, variance ** 0.5)


def _daily_returns(values: list[float]) -> list[float]:
    returns: list[float] = []
    for previous, current in zip(values, values[1:]):
        if previous:
            returns.append(current / previous - 1.0)
    return returns


def _trend_term(score: float, technical: TechnicalSignal, return_mean: float, days: int) -> float:
    model_drift = score * 0.035 / max(days, 1)
    trend_inputs = [
        technical.momentum_7d_pct,
        technical.momentum_14d_pct,
        technical.momentum_30d_pct,
    ]
    trend_values = [value / 100.0 for value in trend_inputs if value is not None]
    recent_trend = (sum(trend_values) / len(trend_values) / max(days, 1)) if trend_values else 0.0
    return max(-0.012, min(0.012, return_mean * 0.25 + model_drift + recent_trend * 0.35))


def _constrain_daily_return(value: float, atr_pct: float | None) -> float:
    cap = max(0.015, min(0.07, (atr_pct or 0.012) * 2.2))
    return max(-cap, min(cap, value))


def _apply_support_resistance(price: float, support: float, resistance: float, rng: random.Random, day: int, days: int) -> float:
    if support <= 0 or resistance <= support:
        return price
    late_factor = min(1.0, day / max(days, 1))
    if price < support:
        rebound = 0.22 + 0.18 * (1.0 - late_factor) + rng.random() * 0.08
        return price + (support - price) * rebound
    if price > resistance:
        fade = 0.18 + rng.random() * 0.10
        return price - (price - resistance) * fade
    return price


def _percentile(sorted_values: list[float], percentile: float) -> float:
    if not sorted_values:
        return 0.0
    position = (len(sorted_values) - 1) * percentile
    lower = int(position)
    upper = min(lower + 1, len(sorted_values) - 1)
    weight = position - lower
    return sorted_values[lower] * (1.0 - weight) + sorted_values[upper] * weight


def _projection_seed(market: MarketSnapshot, prediction: PredictionResult) -> int:
    seed_text = f"{market.gold_price:.2f}:{prediction.score:.4f}:{market.gold_history[-1].date if market.gold_history else ''}"
    return sum(ord(char) for char in seed_text)


def _projection_confidence(base_confidence: float, score: float, progress: float) -> float:
    """Decay confidence as the forecast horizon extends."""
    direction_bonus = min(0.06, abs(score) * 0.08)
    horizon_decay = 0.22 * progress
    late_horizon_penalty = 0.06 * max(0.0, progress - 0.55)
    confidence = base_confidence + direction_bonus - horizon_decay - late_horizon_penalty
    return round(max(0.35, min(0.92, confidence)), 3)

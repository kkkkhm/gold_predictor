from __future__ import annotations

from dataclasses import dataclass

from modules.market_data import MacroSnapshot, MarketSnapshot
from modules.sentiment_analyzer import SentimentResult
from modules.technical_indicators import TechnicalSignal


@dataclass(frozen=True)
class PredictionResult:
    trend: str
    score: float
    confidence: float
    technical_score: float
    macro_score: float
    sentiment_score: float
    safe_haven_score: float
    factor_scores: dict[str, float]
    reasons: list[str]
    risks: list[str]


class GoldTrendPredictor:
    """Combines technical, macro, sentiment, and safe-haven factors into one score."""

    def predict(
        self,
        technical: TechnicalSignal,
        sentiment: SentimentResult,
        macro: MacroSnapshot,
        market: MarketSnapshot,
    ) -> PredictionResult:
        macro_score, macro_reasons, macro_risks = self._score_macro(macro)
        cross_asset_score, cross_asset_reasons, cross_asset_risks = self._score_cross_asset(macro, market)
        risk_regime_score, risk_regime_reasons = self._score_risk_regime(technical, sentiment)
        safe_haven_component = min(0.35, sentiment.safe_haven_score) * 0.8

        combined = (
            technical.score * 0.32
            + macro_score * 0.28
            + sentiment.score * 0.18
            + cross_asset_score * 0.12
            + risk_regime_score * 0.05
            + safe_haven_component * 0.05
        )
        combined = max(-1.0, min(1.0, combined))

        if combined > 0.2:
            trend = "上涨"
        elif combined < -0.2:
            trend = "下跌"
        else:
            trend = "震荡"

        confidence = self._confidence(combined, technical, sentiment, macro)
        factor_scores = {
            "technical": round(technical.score, 3),
            "macro": round(macro_score, 3),
            "news": round(sentiment.score, 3),
            "cross_asset": round(cross_asset_score, 3),
            "risk_regime": round(risk_regime_score, 3),
            "safe_haven": round(safe_haven_component, 3),
        }
        reasons = technical.reasons[:5] + macro_reasons[:5] + cross_asset_reasons[:4] + risk_regime_reasons[:3] + sentiment.reasons[:4]
        risks = macro_risks + cross_asset_risks + self._sentiment_risks(sentiment) + self._technical_risks(technical, trend)

        if not risks:
            risks.append("实时数据源或新闻覆盖不足可能影响判断。")

        return PredictionResult(
            trend=trend,
            score=combined,
            confidence=confidence,
            technical_score=technical.score,
            macro_score=macro_score,
            sentiment_score=sentiment.score,
            safe_haven_score=safe_haven_component,
            factor_scores=factor_scores,
            reasons=reasons,
            risks=risks[:8],
        )

    def _score_macro(self, macro: MacroSnapshot) -> tuple[float, list[str], list[str]]:
        score = 0.0
        reasons: list[str] = []
        risks: list[str] = []

        if macro.dollar_5d_change_pct is not None:
            if macro.dollar_5d_change_pct < -0.3:
                score += 0.25
                reasons.append(f"美元指数 5 日变动 {macro.dollar_5d_change_pct:.2f}%，美元走弱利多黄金")
            elif macro.dollar_5d_change_pct > 0.3:
                score -= 0.25
                reasons.append(f"美元指数 5 日变动 {macro.dollar_5d_change_pct:.2f}%，美元走强压制黄金")
                risks.append("美元继续走强可能压制黄金反弹。")

        if macro.treasury_5d_change_pct is not None:
            if macro.treasury_5d_change_pct < -1.0:
                score += 0.25
                reasons.append(f"10 年期美债收益率 5 日回落 {macro.treasury_5d_change_pct:.2f}%，降低持有黄金机会成本")
            elif macro.treasury_5d_change_pct > 1.0:
                score -= 0.25
                reasons.append(f"10 年期美债收益率 5 日上行 {macro.treasury_5d_change_pct:.2f}%，提高黄金机会成本")
                risks.append("美债收益率进一步上行会削弱无息资产吸引力。")

        if macro.cpi_yoy_pct is not None:
            if macro.cpi_yoy_pct >= 3.0:
                score += 0.10
                reasons.append(f"CPI 同比约 {macro.cpi_yoy_pct:.2f}%，通胀韧性对黄金有一定支撑")
                risks.append("若通胀强化加息或延迟降息预期，利多可能转为利空。")
            elif macro.cpi_yoy_pct < 2.4:
                score -= 0.05
                reasons.append(f"CPI 同比约 {macro.cpi_yoy_pct:.2f}%，通胀压力偏低")

        if macro.crude_5d_change_pct is not None and macro.crude_5d_change_pct > 2.0:
            score += 0.05
            reasons.append(f"原油 5 日上涨 {macro.crude_5d_change_pct:.2f}%，可能推升通胀预期")

        return max(-1.0, min(1.0, score)), reasons or ["宏观因子没有明显方向，按中性处理"], risks

    def _score_cross_asset(self, macro: MacroSnapshot, market: MarketSnapshot) -> tuple[float, list[str], list[str]]:
        score = 0.0
        reasons: list[str] = []
        risks: list[str] = []

        if macro.silver_5d_change_pct is not None:
            if macro.silver_5d_change_pct > 1.0 and market.gold_5d_change_pct > 0:
                score += 0.18
                reasons.append(f"白银 5 日上涨 {macro.silver_5d_change_pct:.2f}%，贵金属板块共振偏多")
            elif macro.silver_5d_change_pct < -1.0 and market.gold_5d_change_pct < 0:
                score -= 0.18
                reasons.append(f"白银 5 日下跌 {macro.silver_5d_change_pct:.2f}%，贵金属板块共振偏弱")

        if macro.gold_silver_ratio is not None:
            if macro.gold_silver_ratio > 90:
                score += 0.08
                reasons.append(f"金银比约 {macro.gold_silver_ratio:.1f}，避险偏好更集中于黄金")
            elif macro.gold_silver_ratio < 70:
                score -= 0.05
                reasons.append(f"金银比约 {macro.gold_silver_ratio:.1f}，资金风险偏好相对更强")

        if macro.crude_5d_change_pct is not None and macro.crude_5d_change_pct < -3.0:
            score -= 0.08
            reasons.append(f"原油 5 日下跌 {macro.crude_5d_change_pct:.2f}%，通胀交易降温")
            risks.append("若大宗商品继续回落，通胀对黄金的支撑可能减弱。")

        return max(-1.0, min(1.0, score)), reasons or ["跨资产联动未形成强方向"], risks

    @staticmethod
    def _score_risk_regime(technical: TechnicalSignal, sentiment: SentimentResult) -> tuple[float, list[str]]:
        score = 0.0
        reasons: list[str] = []
        if sentiment.safe_haven_score > 0.12:
            score += 0.15
            reasons.append("避险新闻密度上升，提高黄金风险溢价")
        if technical.volatility_20d_pct is not None and technical.volatility_20d_pct > 1.5:
            score += 0.05 if sentiment.score >= 0 else -0.05
            reasons.append("波动率抬升，趋势判断更依赖新闻与宏观方向")
        return max(-1.0, min(1.0, score)), reasons or ["风险环境未出现明显偏移"]

    @staticmethod
    def _confidence(score: float, technical: TechnicalSignal, sentiment: SentimentResult, macro: MacroSnapshot) -> float:
        data_quality = 0.58
        if technical.ma_short is not None and technical.rsi is not None:
            data_quality += 0.15
        if technical.momentum_20d_pct is not None and technical.volatility_20d_pct is not None:
            data_quality += 0.05
        if sentiment.positive_count + sentiment.negative_count + sentiment.neutral_count >= 8:
            data_quality += 0.10
        if macro.silver is not None and macro.gold_silver_ratio is not None:
            data_quality += 0.05
        if not macro.data_notes:
            data_quality += 0.10
        direction_strength = min(0.20, abs(score) * 0.25)
        return round(min(0.90, data_quality + direction_strength), 2)

    @staticmethod
    def _sentiment_risks(sentiment: SentimentResult) -> list[str]:
        risks: list[str] = []
        if sentiment.label == "利多黄金":
            risks.append("若避险新闻降温，新闻面支撑可能快速减弱。")
        elif sentiment.label == "利空黄金":
            risks.append("若出现突发地缘政治或金融风险事件，新闻面可能反转利多黄金。")
        return risks

    @staticmethod
    def _technical_risks(technical: TechnicalSignal, trend: str) -> list[str]:
        if trend == "上涨" and technical.rsi is not None and technical.rsi > 70:
            return ["技术指标偏热，短线可能先回调再选择方向。"]
        if trend == "下跌" and technical.rsi is not None and technical.rsi < 35:
            return ["技术指标接近超卖，继续下跌空间可能受限。"]
        return []

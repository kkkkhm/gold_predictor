from __future__ import annotations

from dataclasses import dataclass
from statistics import mean, pstdev

from modules.market_data import PricePoint


@dataclass(frozen=True)
class TechnicalSignal:
    ma_5: float | None
    ma_10: float | None
    ma_short: float | None
    ma_mid: float | None
    ma_long: float | None
    rsi: float | None
    macd: float | None
    macd_signal: float | None
    bollinger_position: float | None
    momentum_5d_pct: float | None
    momentum_7d_pct: float | None
    momentum_14d_pct: float | None
    momentum_20d_pct: float | None
    momentum_30d_pct: float | None
    volatility_20d_pct: float | None
    volatility_60d_pct: float | None
    atr_14: float | None
    max_drawdown_60d_pct: float | None
    support: float | None
    resistance: float | None
    support_60d: float | None
    resistance_60d: float | None
    score: float
    summary: str
    reasons: list[str]


class TechnicalAnalyzer:
    """Computes core technical indicators and converts them into a -1..1 score."""

    def analyze(self, history: list[PricePoint]) -> TechnicalSignal:
        closes = [point.close for point in history]
        if len(closes) < 35:
            return TechnicalSignal(None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, 0.0, "数据不足，技术面中性。", ["价格历史不足"])

        ma_5 = self._sma(closes, 5)
        ma_10 = self._sma(closes, 10)
        ma_short = self._sma(closes, 20)
        ma_mid = self._sma(closes, 50)
        ma_long = self._sma(closes, 60) if len(closes) >= 60 else self._sma(closes, 30)
        rsi = self._rsi(closes, 14)
        macd_line, macd_signal = self._macd(closes)
        bollinger_position = self._bollinger_position(closes, 20)
        momentum_5d = self._change_pct(closes, 5)
        momentum_7d = self._change_pct(closes, 7)
        momentum_14d = self._change_pct(closes, 14)
        momentum_20d = self._change_pct(closes, 20)
        momentum_30d = self._change_pct(closes, 30)
        volatility_20d = self._return_volatility_pct(closes, 20)
        volatility_60d = self._return_volatility_pct(closes, 60)
        atr_14 = self._atr_from_closes(closes, 14)
        max_drawdown_60d = self._max_drawdown_pct(closes[-60:])
        support = min(closes[-20:])
        resistance = max(closes[-20:])
        support_60d = min(closes[-60:])
        resistance_60d = max(closes[-60:])

        score = 0.0
        reasons: list[str] = []
        latest = closes[-1]

        if ma_5 and ma_10 and ma_short:
            if ma_5 > ma_10 > ma_short:
                score += 0.15
                reasons.append("MA5、MA10、MA20 短线多头排列")
            elif ma_5 < ma_10 < ma_short:
                score -= 0.15
                reasons.append("MA5、MA10、MA20 短线空头排列")

        if ma_short and ma_mid and ma_long:
            if ma_short > ma_mid > ma_long:
                score += 0.30
                reasons.append("MA20、MA50、MA60 多头排列，趋势结构偏强")
            elif ma_short > ma_long:
                score += 0.18
                reasons.append("短期均线高于长期均线，趋势偏强")
            elif ma_short < ma_mid < ma_long:
                score -= 0.30
                reasons.append("MA20、MA50、MA60 空头排列，趋势结构偏弱")
            else:
                score -= 0.18
                reasons.append("短期均线低于长期均线，趋势偏弱")

        if momentum_5d is not None and momentum_20d is not None:
            if momentum_5d > 0.6 and momentum_20d > 1.5:
                score += 0.18
                reasons.append(f"5 日和 20 日动量同步偏强（{momentum_5d:.2f}% / {momentum_20d:.2f}%）")
            elif momentum_5d < -0.6 and momentum_20d < -1.5:
                score -= 0.18
                reasons.append(f"5 日和 20 日动量同步偏弱（{momentum_5d:.2f}% / {momentum_20d:.2f}%）")

        if momentum_7d is not None and momentum_14d is not None and momentum_30d is not None:
            if momentum_7d < 0 and momentum_14d < 0 and momentum_30d < 0:
                score -= 0.12
                reasons.append(f"7/14/30 日趋势均偏弱（{momentum_7d:.2f}% / {momentum_14d:.2f}% / {momentum_30d:.2f}%）")
            elif momentum_7d > 0 and momentum_14d > 0 and momentum_30d > 0:
                score += 0.12
                reasons.append(f"7/14/30 日趋势均偏强（{momentum_7d:.2f}% / {momentum_14d:.2f}% / {momentum_30d:.2f}%）")

        if rsi is not None:
            if 50 <= rsi <= 70:
                score += 0.15
                reasons.append(f"RSI {rsi:.1f} 处于偏强但未明显过热区间")
            elif rsi > 75:
                score -= 0.10
                reasons.append(f"RSI {rsi:.1f} 偏高，短线存在回落风险")
            elif rsi < 40:
                score -= 0.15
                reasons.append(f"RSI {rsi:.1f} 偏弱")

        if macd_line is not None and macd_signal is not None:
            if macd_line > macd_signal:
                score += 0.20
                reasons.append("MACD 位于信号线上方")
            else:
                score -= 0.20
                reasons.append("MACD 位于信号线下方")

        if bollinger_position is not None:
            if 0.2 <= bollinger_position <= 0.8:
                reasons.append("价格处于布林带中性区域")
            elif bollinger_position > 0.9:
                score -= 0.10
                reasons.append("价格接近布林带上轨，追高风险上升")
            elif bollinger_position < 0.1:
                score += 0.10
                reasons.append("价格接近布林带下轨，可能存在修复需求")

        if ma_short and latest > ma_short:
            score += 0.10
            reasons.append("现价高于 20 日均线")

        if volatility_20d is not None and volatility_20d > 1.8:
            score *= 0.85
            reasons.append(f"20 日波动率 {volatility_20d:.2f}%，方向信号需要折减")

        if atr_14 is not None:
            reasons.append(f"ATR14 约 {atr_14:.2f}，用于约束未来价格区间宽度")

        if max_drawdown_60d is not None and max_drawdown_60d < -8:
            reasons.append(f"近 60 日最大回撤 {max_drawdown_60d:.2f}%，下跌波动风险偏高")

        if support and resistance and resistance > support:
            position = (latest - support) / (resistance - support)
            if position > 0.85:
                reasons.append("现价接近 20 日阻力区，上行需要放量或宏观配合")
            elif position < 0.15:
                reasons.append("现价接近 20 日支撑区，下方承接需观察")

        score = max(-1.0, min(1.0, score))
        summary = "技术面偏多。" if score > 0.2 else "技术面偏空。" if score < -0.2 else "技术面震荡。"
        return TechnicalSignal(
            ma_5,
            ma_10,
            ma_short,
            ma_mid,
            ma_long,
            rsi,
            macd_line,
            macd_signal,
            bollinger_position,
            momentum_5d,
            momentum_7d,
            momentum_14d,
            momentum_20d,
            momentum_30d,
            volatility_20d,
            volatility_60d,
            atr_14,
            max_drawdown_60d,
            support,
            resistance,
            support_60d,
            resistance_60d,
            score,
            summary,
            reasons,
        )

    @staticmethod
    def _sma(values: list[float], window: int) -> float | None:
        if len(values) < window:
            return None
        return mean(values[-window:])

    @staticmethod
    def _ema_series(values: list[float], window: int) -> list[float]:
        alpha = 2.0 / (window + 1.0)
        ema = [values[0]]
        for value in values[1:]:
            ema.append(alpha * value + (1 - alpha) * ema[-1])
        return ema

    def _macd(self, values: list[float]) -> tuple[float | None, float | None]:
        if len(values) < 35:
            return None, None
        ema12 = self._ema_series(values, 12)
        ema26 = self._ema_series(values, 26)
        macd_values = [a - b for a, b in zip(ema12, ema26)]
        signal_values = self._ema_series(macd_values, 9)
        return macd_values[-1], signal_values[-1]

    @staticmethod
    def _rsi(values: list[float], window: int) -> float | None:
        if len(values) <= window:
            return None
        gains: list[float] = []
        losses: list[float] = []
        recent = values[-window - 1 :]
        for previous, current in zip(recent, recent[1:]):
            change = current - previous
            gains.append(max(change, 0.0))
            losses.append(abs(min(change, 0.0)))
        avg_gain = mean(gains)
        avg_loss = mean(losses)
        if avg_loss == 0:
            return 100.0
        rs = avg_gain / avg_loss
        return 100.0 - (100.0 / (1.0 + rs))

    @staticmethod
    def _bollinger_position(values: list[float], window: int) -> float | None:
        if len(values) < window:
            return None
        sample = values[-window:]
        mid = mean(sample)
        std = pstdev(sample)
        if std == 0:
            return 0.5
        lower = mid - 2 * std
        upper = mid + 2 * std
        return (values[-1] - lower) / (upper - lower)

    @staticmethod
    def _change_pct(values: list[float], periods: int) -> float | None:
        if len(values) <= periods or values[-periods - 1] == 0:
            return None
        return (values[-1] / values[-periods - 1] - 1.0) * 100.0

    @staticmethod
    def _return_volatility_pct(values: list[float], window: int) -> float | None:
        if len(values) <= window:
            return None
        returns = []
        sample = values[-window - 1 :]
        for previous, current in zip(sample, sample[1:]):
            if previous:
                returns.append((current / previous - 1.0) * 100.0)
        if not returns:
            return None
        return pstdev(returns)

    @staticmethod
    def _atr_from_closes(values: list[float], window: int) -> float | None:
        if len(values) <= window:
            return None
        ranges = [abs(current - previous) for previous, current in zip(values[-window - 1 :], values[-window:])]
        return mean(ranges) if ranges else None

    @staticmethod
    def _max_drawdown_pct(values: list[float]) -> float | None:
        if not values:
            return None
        peak = values[0]
        max_drawdown = 0.0
        for value in values:
            peak = max(peak, value)
            if peak:
                max_drawdown = min(max_drawdown, (value / peak - 1.0) * 100.0)
        return max_drawdown

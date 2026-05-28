from __future__ import annotations

from datetime import datetime

from modules.market_data import MarketSnapshot
from modules.news_collector import NewsItem
from modules.predictor import PredictionResult
from modules.sentiment_analyzer import SentimentResult
from modules.technical_indicators import TechnicalSignal


class ReportGenerator:
    """Creates a human-readable Markdown research report."""

    def generate(
        self,
        market: MarketSnapshot,
        technical: TechnicalSignal,
        sentiment: SentimentResult,
        prediction: PredictionResult,
        news_items: list[NewsItem],
        projection: list[dict] | None = None,
    ) -> str:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "# 黄金未来两周涨跌趋势预测报告",
            "",
            f"生成时间：{now}",
            "",
            "> 免责声明：本报告仅用于研究和辅助判断，不构成任何投资建议。",
            "",
            "## 预测结论",
            "",
            f"- 未来两周预测：**{prediction.trend}**",
            f"- 综合评分：**{prediction.score:.3f}**（> 0.2 看涨，< -0.2 看跌，其余震荡）",
            f"- 置信度：**{prediction.confidence:.0%}**",
            "",
            "## 当前黄金价格趋势",
            "",
            f"- 黄金实时参考价格：{market.gold_price:.2f} 美元/盎司",
            f"- 美元兑人民币参考汇率：{self._fmt(market.usd_cny)}",
            f"- 折合人民币金价：{self._fmt(market.gold_price_cny_per_gram)} 元/克",
            f"- 黄金 5 日变动：{market.gold_5d_change_pct:.2f}%",
            "",
            "## 技术面判断",
            "",
            f"- 结论：{technical.summary}",
            f"- 技术面评分：{prediction.technical_score:.3f}",
            f"- MA5：{self._fmt(technical.ma_5)}",
            f"- MA10：{self._fmt(technical.ma_10)}",
            f"- MA20：{self._fmt(technical.ma_short)}",
            f"- MA50：{self._fmt(technical.ma_mid)}",
            f"- MA60/长周期均线：{self._fmt(technical.ma_long)}",
            f"- RSI：{self._fmt(technical.rsi)}",
            f"- MACD：{self._fmt(technical.macd)}，信号线：{self._fmt(technical.macd_signal)}",
            f"- 布林带位置：{self._fmt(technical.bollinger_position)}",
            f"- 5 日动量：{self._fmt_pct(technical.momentum_5d_pct)}，20 日动量：{self._fmt_pct(technical.momentum_20d_pct)}",
            f"- 7/14/30 日趋势：{self._fmt_pct(technical.momentum_7d_pct)} / {self._fmt_pct(technical.momentum_14d_pct)} / {self._fmt_pct(technical.momentum_30d_pct)}",
            f"- 20 日波动率：{self._fmt_pct(technical.volatility_20d_pct)}",
            f"- 60 日波动率：{self._fmt_pct(technical.volatility_60d_pct)}",
            f"- ATR14：{self._fmt(technical.atr_14)}",
            f"- 近 60 日最大回撤：{self._fmt_pct(technical.max_drawdown_60d_pct)}",
            f"- 近期支撑位/压力位：{self._fmt(technical.support)} / {self._fmt(technical.resistance)}",
            f"- 60 日支撑位/压力位：{self._fmt(technical.support_60d)} / {self._fmt(technical.resistance_60d)}",
            "",
            "## 新闻面判断",
            "",
            f"- 结论：{sentiment.label}",
            f"- 新闻情绪评分：{prediction.sentiment_score:.3f}",
            f"- 避险因子评分：{prediction.safe_haven_score:.3f}",
            f"- 利多/利空/中性新闻数量：{sentiment.positive_count}/{sentiment.negative_count}/{sentiment.neutral_count}",
            "",
            "## 宏观面判断",
            "",
            f"- 宏观评分：{prediction.macro_score:.3f}",
            f"- 美元指数：{self._fmt(market.macro.dollar_index)}，5 日变动：{self._fmt_pct(market.macro.dollar_5d_change_pct)}",
            f"- 10 年期美债收益率：{self._fmt(market.macro.treasury_10y)}，5 日变动：{self._fmt_pct(market.macro.treasury_5d_change_pct)}",
            f"- 原油价格：{self._fmt(market.macro.crude_oil)}，5 日变动：{self._fmt_pct(market.macro.crude_5d_change_pct)}",
            f"- 白银价格：{self._fmt(market.macro.silver)}，5 日变动：{self._fmt_pct(market.macro.silver_5d_change_pct)}",
            f"- 金银比：{self._fmt(market.macro.gold_silver_ratio)}",
            f"- CPI 最新值：{self._fmt(market.macro.cpi_latest)}，同比估算：{self._fmt_pct(market.macro.cpi_yoy_pct)}",
            "",
            "## 模型因子评分",
            "",
            *[f"- {name}: {value:.3f}" for name, value in prediction.factor_scores.items()],
            "",
            "## 未来两周每日预测区间",
            "",
            *self._projection_lines(projection, market.usd_cny),
            "",
            "## 关键价位",
            "",
            f"- 当前价格相对 20 日支撑/压力：{self._position_text(market.gold_price, technical.support, technical.resistance)}",
            f"- 可能反弹位置：接近 {self._fmt(technical.support)} 美元/盎司或预测区间下沿时，需观察 RSI 与 MACD 是否修复。",
            f"- 可能跌破位置：若有效跌破 {self._fmt(technical.support)} 美元/盎司，下一参考支撑为 {self._fmt(technical.support_60d)}。",
            f"- 关键影响因素：{self._key_factor(prediction)}",
            "",
            "## 主要支撑理由",
            "",
            *[f"- {reason}" for reason in prediction.reasons[:10]],
            "",
            "## 主要风险因素",
            "",
            *[f"- {risk}" for risk in prediction.risks],
            "",
            "## 代表性新闻",
            "",
            *[f"- [{item.title}]({item.link}) - {item.source} / {item.keyword}" for item in news_items[:10]],
        ]

        notes = market.source_notes + market.macro.data_notes
        if notes:
            lines.extend(["", "## 数据说明", ""])
            lines.extend([f"- {note}" for note in notes])

        return "\n".join(lines) + "\n"

    @staticmethod
    def _fmt(value: float | None) -> str:
        return "N/A" if value is None else f"{value:.2f}"

    @staticmethod
    def _fmt_pct(value: float | None) -> str:
        return "N/A" if value is None else f"{value:.2f}%"

    def _projection_lines(self, projection: list[dict] | None, usd_cny: float | None) -> list[str]:
        if not projection:
            return ["- 暂无预测区间。"]
        lines: list[str] = []
        for index, row in enumerate(projection[1:15], start=1):
            lower = row.get("lower")
            mid = row.get("expected")
            upper = row.get("upper")
            if usd_cny and "lower_cny_per_gram" in row:
                cny = f"，折合 {row['lower_cny_per_gram']:.2f}-{row['upper_cny_per_gram']:.2f} 元/克"
            else:
                cny = ""
            lines.append(f"- Day {index}（{row.get('date')}）：预计 {lower:.2f}-{upper:.2f}，中位数 {mid:.2f}{cny}")
        return lines

    def _position_text(self, price: float, support: float | None, resistance: float | None) -> str:
        if support is None or resistance is None or resistance <= support:
            return "支撑压力数据不足。"
        if price < support:
            return f"低于支撑区（当前 {price:.2f}，支撑 {support:.2f}）"
        if price > resistance:
            return f"高于压力区（当前 {price:.2f}，压力 {resistance:.2f}）"
        position = (price - support) / (resistance - support)
        if position < 0.2:
            return f"接近支撑区（{position:.0%} 分位）"
        if position > 0.8:
            return f"接近压力区（{position:.0%} 分位）"
        return f"位于支撑和压力之间（{position:.0%} 分位）"

    def _key_factor(self, prediction: PredictionResult) -> str:
        if not prediction.factor_scores:
            return "暂无显著因子。"
        key, value = max(prediction.factor_scores.items(), key=lambda item: abs(item[1]))
        return f"{key} 因子（{value:.3f}）"

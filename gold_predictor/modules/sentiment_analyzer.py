from __future__ import annotations

import os
from dataclasses import dataclass

from modules.news_collector import NewsItem


BULLISH_TERMS = {
    "safe haven": 0.20,
    "geopolitical": 0.18,
    "war": 0.20,
    "conflict": 0.18,
    "risk": 0.10,
    "inflation": 0.14,
    "rate cut": 0.22,
    "lower yields": 0.20,
    "central bank buying": 0.22,
    "央行购金": 0.22,
    "地缘政治": 0.18,
    "避险": 0.20,
    "降息": 0.22,
    "通胀": 0.14,
}

BEARISH_TERMS = {
    "strong dollar": -0.22,
    "dollar rises": -0.18,
    "higher yields": -0.22,
    "rate hike": -0.22,
    "hawkish": -0.18,
    "disinflation": -0.12,
    "risk appetite": -0.12,
    "美元走强": -0.22,
    "美元指数": -0.10,
    "美债收益率上升": -0.22,
    "加息": -0.22,
    "鹰派": -0.18,
}


@dataclass(frozen=True)
class SentimentResult:
    score: float
    label: str
    positive_count: int
    negative_count: int
    neutral_count: int
    safe_haven_score: float
    reasons: list[str]
    provider: str


class SentimentAnalyzer:
    """Rule-based sentiment analyzer with a future LLM extension point."""

    def __init__(self, use_llm: bool | None = None):
        self.use_llm = use_llm if use_llm is not None else os.getenv("GOLD_PREDICTOR_USE_LLM") == "1"

    def analyze(self, news_items: list[NewsItem]) -> SentimentResult:
        # Extension point: wire OpenAI/local LLM analysis here without changing pipeline contracts.
        if self.use_llm:
            return self._analyze_with_llm_fallback(news_items)
        return self._analyze_rules(news_items)

    def _analyze_with_llm_fallback(self, news_items: list[NewsItem]) -> SentimentResult:
        # Keep first version API-key safe. Users can implement this using OPENAI_API_KEY or a local model.
        result = self._analyze_rules(news_items)
        result.reasons.append("LLM 分析开关已开启，但当前版本未配置模型客户端，已回退到规则分析。")
        return result

    def _analyze_rules(self, news_items: list[NewsItem]) -> SentimentResult:
        if not news_items:
            return SentimentResult(0.0, "中性", 0, 0, 0, 0.0, ["未获取到新闻，新闻面按中性处理"], "keyword-rules")

        item_scores: list[float] = []
        safe_haven_score = 0.0
        reasons: list[str] = []

        for item in news_items:
            text = f"{item.title} {item.summary} {item.keyword}".lower()
            score = 0.0
            matched: list[str] = []
            for term, weight in BULLISH_TERMS.items():
                if term.lower() in text:
                    score += weight
                    matched.append(term)
                    if term.lower() in {"safe haven", "geopolitical", "war", "conflict", "risk", "地缘政治", "避险"}:
                        safe_haven_score += abs(weight)
            for term, weight in BEARISH_TERMS.items():
                if term.lower() in text:
                    score += weight
                    matched.append(term)
            score = max(-1.0, min(1.0, score))
            item_scores.append(score)
            if matched and len(reasons) < 8:
                reasons.append(f"{item.title} | 命中: {', '.join(matched[:4])}")

        avg_score = sum(item_scores) / len(item_scores)
        positive_count = sum(1 for score in item_scores if score > 0.05)
        negative_count = sum(1 for score in item_scores if score < -0.05)
        neutral_count = len(item_scores) - positive_count - negative_count
        label = "利多黄金" if avg_score > 0.08 else "利空黄金" if avg_score < -0.08 else "中性"
        safe_haven_score = min(1.0, safe_haven_score / max(len(news_items), 1))

        if not reasons:
            reasons.append("新闻标题未出现强烈方向性关键词，新闻面偏中性。")

        return SentimentResult(avg_score, label, positive_count, negative_count, neutral_count, safe_haven_score, reasons, "keyword-rules")

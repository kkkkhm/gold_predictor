from __future__ import annotations

import html
import logging
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone

LOGGER = logging.getLogger(__name__)


KEYWORDS = [
    "gold price",
    "gold forecast",
    "XAUUSD",
    "Federal Reserve",
    "US dollar index",
    "US Treasury yields",
    "inflation",
    "CPI",
    "geopolitical risk",
    "central bank gold buying",
    "黄金价格",
    "美联储",
    "美国通胀",
    "美元指数",
    "美债收益率",
    "地缘政治",
    "央行购金",
]


@dataclass(frozen=True)
class NewsItem:
    title: str
    link: str
    source: str
    published: str
    keyword: str
    summary: str = ""


class NewsCollector:
    """Collects gold-related news from Google News RSS with deterministic fallback."""

    def __init__(self, keywords: list[str] | None = None, max_per_keyword: int = 4, timeout: int = 8):
        self.keywords = keywords or KEYWORDS
        self.max_per_keyword = max_per_keyword
        self.timeout = timeout

    def collect(self) -> list[NewsItem]:
        items: list[NewsItem] = []
        seen_links: set[str] = set()

        for keyword in self.keywords:
            try:
                for item in self._fetch_google_news(keyword):
                    if item.link not in seen_links:
                        seen_links.add(item.link)
                        items.append(item)
                time.sleep(0.1)
            except Exception as exc:
                LOGGER.warning("News fetch failed for %s: %s", keyword, exc)

        return items or self._fallback_news()

    def _fetch_google_news(self, keyword: str) -> list[NewsItem]:
        query = urllib.parse.quote_plus(keyword)
        url = (
            "https://news.google.com/rss/search?"
            f"q={query}%20when:7d&hl=en-US&gl=US&ceid=US:en"
        )
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 gold-research-bot/1.0"},
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            payload = response.read()

        root = ET.fromstring(payload)
        parsed: list[NewsItem] = []
        for xml_item in root.findall(".//item")[: self.max_per_keyword]:
            title = html.unescape(xml_item.findtext("title", default="")).strip()
            link = xml_item.findtext("link", default="").strip()
            published = xml_item.findtext("pubDate", default="").strip()
            source_node = xml_item.find("source")
            source = source_node.text.strip() if source_node is not None and source_node.text else "Google News"
            if title:
                parsed.append(
                    NewsItem(
                        title=title,
                        link=link,
                        source=source,
                        published=published,
                        keyword=keyword,
                    )
                )
        return parsed

    def _fallback_news(self) -> list[NewsItem]:
        today = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")
        return [
            NewsItem(
                title="Gold holds firm as investors watch Federal Reserve rate path and inflation data",
                link="fallback://gold-fed-inflation",
                source="Fallback research sample",
                published=today,
                keyword="gold price",
            ),
            NewsItem(
                title="US dollar index and Treasury yields edge higher, limiting gold upside",
                link="fallback://dollar-yields",
                source="Fallback research sample",
                published=today,
                keyword="US dollar index",
            ),
            NewsItem(
                title="Geopolitical risk and central bank gold buying keep safe-haven demand supported",
                link="fallback://safe-haven",
                source="Fallback research sample",
                published=today,
                keyword="geopolitical risk",
            ),
        ]

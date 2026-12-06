"""Turn RSS feeds into article dictionaries for the ingestion pipeline."""

from datetime import datetime

import feedparser
import httpx
from loguru import logger

from ingestion.sources import RSS_SOURCES

MAX_ENTRIES_PER_FEED = 20


def parse_date(entry) -> datetime:
    for field in ("published_parsed", "updated_parsed", "created_parsed"):
        date = entry.get(field)
        if date:
            try:
                # Feedparser normalizes parsed timestamps to UTC.
                return datetime(*date[:6])
            except (TypeError, ValueError):
                continue
    return datetime.utcnow()


def fetch_feed(source: dict) -> list[dict]:
    name = source["name"]
    try:
        response = httpx.get(
            source["url"],
            headers={"User-Agent": feedparser.USER_AGENT},
            follow_redirects=True,
            timeout=15,
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        logger.warning(f"Could not fetch {name}: {error}")
        return []

    # The final URL lets Feedparser resolve relative links in redirected feeds.
    headers = {
        "content-location": str(response.url),
        "content-type": response.headers.get("content-type", ""),
    }
    feed = feedparser.parse(response.content, response_headers=headers)
    if feed.bozo and not feed.entries:
        logger.warning(f"Could not parse {name}: {feed.bozo_exception}")
        return []

    articles = [
        {
            "title": entry.get("title", "No Title").strip(),
            "content": entry.get("summary") or entry.get("description", ""),
            "source": name,
            "url": entry["link"],
            "category": source.get("category", "General"),
            "published_date": parse_date(entry),
        }
        for entry in feed.entries[:MAX_ENTRIES_PER_FEED]
        if entry.get("link")
    ]
    logger.info(f"Fetched {len(articles)} articles from {name}")
    return articles


def fetch_all_feeds(sources: list[dict] | None = None) -> list[dict]:
    feeds = RSS_SOURCES if sources is None else sources
    return [article for source in feeds for article in fetch_feed(source)]

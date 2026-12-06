"""Recognize category, source and date phrases in a search query."""

import re

from ingestion.sources import RSS_SOURCES

CATEGORY_ALIASES = {
    "ai": "Artificial Intelligence",
    "artificial intelligence": "Artificial Intelligence",
    "machine learning": "Artificial Intelligence",
    "ml": "Artificial Intelligence",
    "tech": "Technology",
    "technology": "Technology",
    "politics": "Politics",
    "political": "Politics",
    "business": "Business",
    "finance": "Business",
    "economy": "Business",
    "science": "Science",
    "cyber": "Cybersecurity",
    "cybersecurity": "Cybersecurity",
    "security": "Cybersecurity",
    "sports": "Sports",
    "sport": "Sports",
}

SOURCE_ALIASES = {feed["name"].lower(): feed["name"] for feed in RSS_SOURCES}
SOURCE_ALIASES.update({
    "bbc": "BBC News",
    "cnbc": "CNBC Tech",
    "hugging face": "Hugging Face Blog",
    "mit tech review": "MIT Tech Review AI",
    "nature": "Nature News",
    "venturebeat": "VentureBeat AI",
})

DATE_PATTERNS = {
    r"\blast\s+24\s+hours?\b": 1,
    r"\btoday\b": 1,
    r"\byesterday\b": 2,
    r"\blast\s+week\b|\bthis\s+week\b": 7,
    r"\blast\s+month\b|\bthis\s+month\b": 30,
}


def _find_alias(query: str, aliases: dict[str, str]) -> str | None:
    for alias, label in aliases.items():
        if re.search(rf"\b{re.escape(alias)}\b", query):
            return label
    return None


def _find_days(query: str) -> int | None:
    for pattern, days in DATE_PATTERNS.items():
        if re.search(pattern, query):
            return days
    match = re.search(r"\blast\s+(\d+)\s+days?\b", query)
    if match:
        try:
            return int(match[1]) or None
        except ValueError:
            return None
    return None


def parse_query(query: str) -> dict:
    text = query.lower()
    # Prefer a longer source name when names overlap, such as BBC Sport and BBC.
    sources_by_length = dict(sorted(SOURCE_ALIASES.items(), key=lambda item: -len(item[0])))
    return {
        "category": _find_alias(text, CATEGORY_ALIASES),
        "source": _find_alias(text, sources_by_length),
        "days": _find_days(text),
    }

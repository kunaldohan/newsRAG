"""Look up matching vectors in ChromaDB and load their article records from SQLite."""

from loguru import logger

from database.models import Article
from database.sqlite_manager import SQLiteManager
from embeddings.chroma_store import semantic_search
from ingestion.cleaner import get_preview

db = SQLiteManager()


def _search_result(article: Article, score: float, snippet: str = "") -> dict:
    result = article.to_dict()
    result.pop("created_at")
    result["content"] = result["content"] or ""
    result["published_date"] = result["published_date"] or ""
    result["preview"] = get_preview(result["content"] or snippet)
    result["score"] = score
    return result


def search_articles(
    query: str,
    category: str | None = None,
    source: str | None = None,
    days: int | None = None,
    n_results: int = 10,
) -> list[dict]:
    # Filter by date before ranking, using IDs from SQLite so older indexes still work.
    eligible_ids = db.get_recent_article_ids(days) if days else None
    hits = semantic_search(query, n_results, category, source, eligible_ids)
    if hits:
        articles = db.get_articles_by_ids([hit["article_id"] for hit in hits])
        results = [
            _search_result(articles[hit["article_id"]], hit["score"], hit["snippet"] or "")
            for hit in hits
            if hit["article_id"] in articles
        ]
        if results:
            return results

    # Browse recent records if the vector index has no matching article.
    logger.info("No matching vector records. Looking for recent articles in SQLite.")
    articles = db.get_articles(category=category, source=source, days=days or 7, limit=n_results)
    return [_search_result(article, score=0.5) for article in articles]

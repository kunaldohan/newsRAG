"""Import RSS articles and index them for search."""

import sys
from pathlib import Path
from threading import Lock

from apscheduler.schedulers.background import BackgroundScheduler
from loguru import logger

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from database.sqlite_manager import SQLiteManager
from embeddings.chroma_store import get_indexed_article_ids, upsert_article
from ingestion.classifier import classify_article
from ingestion.cleaner import clean_text
from ingestion.rss_fetcher import fetch_all_feeds

_ingestion_lock = Lock()
_scheduler = None


def run_ingestion_pipeline() -> dict[str, int]:
    """Save new RSS entries, then index every saved article missing a vector."""
    with _ingestion_lock:
        db = SQLiteManager()
        new_articles = 0
        for article in fetch_all_feeds():
            article["content"] = clean_text(article.get("content"))
            article["category"] = classify_article(
                article["title"], article["content"], fallback_category=article["category"]
            )
            new_articles += db.insert_article(article)

        # A previous indexing attempt may have stopped after committing to SQLite.
        # Compare IDs on every run so those rows are picked up on the next attempt.
        indexed_ids = get_indexed_article_ids()
        pending_ids = [article_id for article_id in db.get_article_ids() if article_id not in indexed_ids]
        embedded = 0
        for start in range(0, len(pending_ids), 100):
            articles = db.get_articles_by_ids(pending_ids[start:start + 100])
            for article in articles.values():
                upsert_article(article)
                embedded += 1

        logger.info(f"Saved {new_articles} new articles and indexed {embedded} articles")
        return {"new_articles": new_articles, "embedded": embedded}


def start_scheduler(interval_minutes: int = 45) -> None:
    """Opt in to periodic ingestion in a process that stays running."""
    global _scheduler
    if _scheduler and _scheduler.running:
        return
    _scheduler = BackgroundScheduler()
    _scheduler.add_job(run_ingestion_pipeline, "interval", minutes=interval_minutes)
    _scheduler.start()


def stop_scheduler() -> None:
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)


if __name__ == "__main__":
    run_ingestion_pipeline()

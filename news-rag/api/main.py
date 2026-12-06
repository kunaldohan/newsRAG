"""Expose NewsRAG's shared search and ingestion flows as HTTP endpoints."""

import sys
from pathlib import Path
from typing import Annotated

from fastapi import BackgroundTasks, FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
from pydantic import BaseModel, Field, StringConstraints

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from database.sqlite_manager import SQLiteManager
from embeddings.chroma_store import get_collection_count
from ingestion.sources import CATEGORIES
from retrieval.search_pipeline import search_news

app = FastAPI(
    title="NewsRAG API",
    description="News retrieval and summarization.",
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

db = SQLiteManager()


class SearchRequest(BaseModel):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    category: str | None = None
    source: str | None = None
    days: int | None = Field(default=None, ge=0)
    n_results: int = Field(default=10, ge=1)


@app.get("/")
def root():
    return {"status": "ok", "service": "NewsRAG API"}


@app.get("/health")
def health():
    return {
        "status": "ok",
        "articles_in_db": db.get_article_count(),
        "articles_in_vector_db": get_collection_count(),
    }


@app.post("/search")
def search(request: SearchRequest):
    return search_news(**request.model_dump())


@app.get("/articles")
def get_articles(
    category: str | None = None,
    source: str | None = None,
    days: int | None = Query(None, ge=0),
    limit: int = Query(20, ge=1, le=100),
):
    articles = db.get_articles(category=category, source=source, days=days, limit=limit)
    return {"articles": [article.to_dict() for article in articles], "count": len(articles)}


@app.get("/categories")
def get_categories():
    return {"categories": CATEGORIES}


@app.get("/sources")
def get_sources():
    return {"sources": ["All Sources", *sorted(db.get_all_sources())]}


@app.get("/stats")
def get_stats():
    return {
        "total_articles": db.get_article_count(),
        "vector_db_count": get_collection_count(),
        "category_counts": db.get_category_counts(),
        "source_counts": db.get_source_counts(),
    }


def _run_ingestion():
    from scheduler.update_news import run_ingestion_pipeline

    try:
        run_ingestion_pipeline()
    except Exception:
        logger.exception("Background ingestion failed")


@app.post("/ingest")
def trigger_ingest(background_tasks: BackgroundTasks):
    # Send the response immediately while FastAPI runs ingestion in the background.
    background_tasks.add_task(_run_ingestion)
    return {"status": "Ingestion started in background"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api.main:app", host="0.0.0.0", port=8000, reload=True)

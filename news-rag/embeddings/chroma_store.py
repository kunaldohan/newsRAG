"""Store article vectors and find the closest matches to a query vector."""

from functools import lru_cache
from pathlib import Path

import chromadb
from chromadb.config import Settings
from loguru import logger

from database.models import Article
from embeddings.embedder import embed_text

CHROMA_PATH = Path(__file__).resolve().parents[1] / "chroma_db"


@lru_cache(maxsize=1)
def get_collection():
    client = chromadb.PersistentClient(
        path=str(CHROMA_PATH),
        settings=Settings(anonymized_telemetry=False),
    )
    return client.get_or_create_collection(
        name="news_articles",
        metadata={"hnsw:space": "cosine"},
    )


def upsert_article(article: Article) -> None:
    # Use the SQLite ID in Chroma so repeated indexing updates the same vector.
    text = f"{article.title}. {(article.content or '')[:500]}".strip()
    get_collection().upsert(
        ids=[str(article.id)],
        embeddings=[embed_text(text)],
        metadatas=[{
            "article_id": article.id,
            "source": article.source,
            "category": article.category or "General",
            "published_date": article.published_date.isoformat() if article.published_date else "",
            "url": article.url,
            "title": article.title[:200],
        }],
        documents=[text[:1000]],
    )


def semantic_search(
    query: str,
    n_results: int,
    category: str | None = None,
    source: str | None = None,
    eligible_ids: list[int] | None = None,
) -> list[dict]:
    collection = get_collection()
    limit = min(n_results, collection.count())
    if limit <= 0 or eligible_ids == []:
        return []

    # Chroma requires an explicit $and when combining metadata conditions.
    conditions = []
    if category and category.lower() != "all":
        conditions.append({"category": category})
    if source and source.lower() not in ("all", "all sources"):
        conditions.append({"source": source})
    if eligible_ids is not None:
        conditions.append({"article_id": {"$in": eligible_ids}})
    where = conditions[0] if len(conditions) == 1 else {"$and": conditions}

    results = collection.query(
        query_embeddings=[embed_text(query)],
        n_results=limit,
        where=where if conditions else None,
        include=["metadatas", "distances", "documents"],
    )
    # Chroma returns a cosine distance, where smaller values are closer.
    return [
        {"article_id": int(metadata["article_id"]), "score": 1.0 - distance, "snippet": document}
        for metadata, distance, document in zip(
            results["metadatas"][0], results["distances"][0], results["documents"][0]
        )
    ]


def get_indexed_article_ids() -> set[int]:
    return {int(article_id) for article_id in get_collection().get(include=[])["ids"]}


def get_collection_count() -> int:
    try:
        return get_collection().count()
    except Exception as error:
        logger.warning(f"Could not read ChromaDB count: {error}")
        return 0

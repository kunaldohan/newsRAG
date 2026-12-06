"""Run the search flow shared by FastAPI and Streamlit."""

from llm.summarizer import generate_summary
from retrieval.query_parser import parse_query
from retrieval.semantic_search import search_articles


def search_news(
    query: str,
    category: str | None = None,
    source: str | None = None,
    days: int | None = None,
    n_results: int = 10,
) -> dict:
    inferred = parse_query(query)

    # An explicit filter from the caller takes priority over a phrase in the query.
    filters = {
        "category": category or inferred["category"],
        "source": source or inferred["source"],
        "days": days or inferred["days"],
    }
    matches = search_articles(query, n_results=n_results, **filters)

    # Chroma returns the nearest matches first. Give Ollama at most five previews.
    result = generate_summary(query, matches[:5])
    return {**result, "filters_applied": filters}

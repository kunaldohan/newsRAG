
"""Render filters, summaries, and article links in the Streamlit dashboard."""

import sys
from datetime import datetime, timezone
from html import escape
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

# Streamlit loads this file as a script, so include the project root for imports.
APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR.parent))

from database.sqlite_manager import SQLiteManager
from embeddings.chroma_store import get_collection_count
from ingestion.sources import CATEGORIES, TIME_RANGES
from llm.summarizer import check_ollama, generate_summary
from retrieval.search_pipeline import search_news
from scheduler.update_news import run_ingestion_pipeline

CATEGORY_LABELS = {
    "All": ("📰", "general"),
    "Technology": ("💻", "technology"),
    "Artificial Intelligence": ("🤖", "ai"),
    "Politics": ("🏛️", "politics"),
    "Business": ("💼", "business"),
    "Science": ("🔬", "science"),
    "Cybersecurity": ("🛡️", "cyber"),
    "Sports": ("⚽", "sports"),
    "General": ("🌐", "general"),
}
CHART_COLORS = ["#7c3aed", "#5b21b6", "#6d28d9", "#4c1d95", "#8b5cf6"]


@st.cache_resource
def get_db() -> SQLiteManager:
    return SQLiteManager()


@st.cache_data(ttl=30, show_spinner=False)
def ollama_is_reachable() -> bool:
    return check_ollama()


def format_date(value: str) -> str:
    if not value:
        return "Unknown date"
    try:
        date = datetime.fromisoformat(value)
    except ValueError:
        return value[:10]
    if date.tzinfo is None:
        # SQLite stores the publication times as UTC without an offset.
        date = date.replace(tzinfo=timezone.utc)
    hours = max(0, int((datetime.now(timezone.utc) - date).total_seconds() / 3600))
    days = hours // 24
    if days == 0:
        return f"{hours}h ago" if hours else "Just now"
    if days == 1:
        return "Yesterday"
    if days < 7:
        return f"{days} days ago"
    return date.strftime("%b %d, %Y")


def select_category(category: str) -> None:
    st.session_state.category_filter = category
    st.session_state.quick_search = True


def show_filters(db: SQLiteManager) -> tuple[dict, bool]:
    with st.sidebar:
        st.markdown('<div class="news-logo">📰 News<span>RAG</span></div>', unsafe_allow_html=True)
        category = st.selectbox("News category", CATEGORIES, key="category_filter")
        time_range = st.selectbox("Time range", list(TIME_RANGES))
        source = st.selectbox("Source", ["All Sources", *sorted(db.get_all_sources())])
        apply_clicked = st.button("🔍 Apply Filters")
        st.divider()
        st.caption("Quick categories")
        for name in CATEGORIES:
            icon, _ = CATEGORY_LABELS[name]
            st.button(f"{icon} {name}", on_click=select_category, args=(name,))
    return {
        "category": None if category == "All" else category,
        "source": None if source == "All Sources" else source,
        "days": TIME_RANGES[time_range],
    }, apply_clicked


def show_article(article: dict) -> None:
    category = article.get("category") or "General"
    icon, color = CATEGORY_LABELS.get(category, CATEGORY_LABELS["General"])
    url = article.get("url") or ""
    link = ""
    if url.startswith(("https://", "http://")):
        link = f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">↗ Read Original Article</a>'

    # RSS titles and previews are external text. Escape them before inserting them into HTML.
    st.markdown(f"""
    <div class="article-card">
        <div class="article-img-placeholder" style="background:rgba(124,58,237,0.1);">{icon}</div>
        <div class="article-body">
            <div class="article-title">{escape(article["title"])}</div>
            <div class="article-meta">
                {escape(article["source"])} · {escape(format_date(article["published_date"]))} ·
                <span class="category-tag cat-{color}">{escape(category)}</span>
            </div>
            <div class="article-preview">{escape(article["preview"])}</div>
            {link}
        </div>
    </div>
    """, unsafe_allow_html=True)


def show_results(query: str, result: dict) -> None:
    badge = "llm-badge" if result.get("ollama_active") else "llm-badge-offline"
    st.markdown(
        f'### Summary <span class="{badge}">{escape(result["powered_by"])}</span>',
        unsafe_allow_html=True,
    )
    st.markdown(result["summary"])
    articles = result["articles"]
    if not articles:
        return

    if st.button("↻ Regenerate Summary"):
        # Reuse the existing articles to regenerate the summary without another search.
        with st.spinner("Regenerating summary..."):
            st.session_state.last_search = (query, {**result, **generate_summary(query, articles)})
        st.rerun()

    st.subheader(f"Top news articles ({len(articles)})")
    for article in articles:
        show_article(article)


def show_source_chart(counts: dict) -> None:
    st.subheader("Top sources")
    if not counts:
        st.caption("Fetch news to see the source distribution.")
        return

    top_sources = sorted(counts.items(), key=lambda item: item[1], reverse=True)[:5]
    sources, totals = zip(*top_sources)
    fig = go.Figure(go.Pie(
        labels=sources,
        values=totals,
        hole=0.6,
        textinfo="none",
        marker=dict(colors=CHART_COLORS, line=dict(color="#0d1117", width=2)),
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", margin=dict(t=0, b=0, l=0, r=0), height=220,
        legend=dict(orientation="h"),
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


def show_status(db: SQLiteManager) -> None:
    st.subheader("System status")
    st.markdown(f"**Saved articles** · {db.get_article_count():,}")
    st.markdown(f"**Indexed articles** · {get_collection_count():,}")
    st.markdown(f"**Ollama** · {'Reachable' if ollama_is_reachable() else 'Offline'}")
    notice = st.session_state.pop("ingestion_notice", None)
    if notice:
        st.success(notice)

    if st.button("🔄 Fetch Latest News"):
        try:
            with st.spinner("Fetching and indexing RSS articles..."):
                result = run_ingestion_pipeline()
        except Exception as error:
            st.error(f"Ingestion failed: {error}")
        else:
            st.session_state.ingestion_notice = (
                f"Saved {result['new_articles']} new articles and indexed {result['embedded']}."
            )
            st.rerun()


def main() -> None:
    st.set_page_config(page_title="NewsRAG", page_icon="📰", layout="wide")
    styles = (APP_DIR / "styles.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{styles}</style>", unsafe_allow_html=True)
    st.markdown(
        '<div class="page-header"><h1>News<span>RAG</span> – News Search & Summarization</h1></div>',
        unsafe_allow_html=True,
    )

    db = get_db()
    filters, apply_clicked = show_filters(db)
    quick_search = st.session_state.pop("quick_search", False)
    main_column, status_column = st.columns([3, 1], gap="large")

    with main_column:
        input_column, button_column = st.columns([5, 1])
        with input_column:
            query = st.text_input(
                "Search news",
                placeholder='Try "AI news from TechCrunch in the last 7 days"',
                label_visibility="collapsed",
            ).strip()
        with button_column:
            submitted = st.button("🔍 Search")

        if query and (submitted or apply_clicked or quick_search):
            try:
                with st.spinner("Searching and summarizing news..."):
                    # Keep the result across Streamlit reruns, including button clicks.
                    st.session_state.last_search = (query, search_news(query, **filters))
            except Exception as error:
                st.error(f"Search failed: {error}")

        if "last_search" in st.session_state:
            show_results(*st.session_state.last_search)
        else:
            st.info("Enter a news topic to get a summary and links to relevant articles.")

        st.markdown(
            '<div class="pipeline-bar">RSS feeds → Clean and classify → SQLite and ChromaDB '
            '→ Search → Summary and sources</div>',
            unsafe_allow_html=True,
        )

    with status_column:
        show_source_chart(db.get_source_counts())
        show_status(db)


if __name__ == "__main__":
    main()

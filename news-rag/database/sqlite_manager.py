"""Read and write the article records stored in SQLite."""

from datetime import datetime, timedelta

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from database.models import Article, SessionLocal, init_db


def _publication_cutoff(days: int) -> datetime:
    now = datetime.utcnow()
    return now - timedelta(days=min(days, now.toordinal() - 1))


class SQLiteManager:
    def __init__(self):
        init_db()

    def insert_article(self, article_data: dict) -> bool:
        with SessionLocal() as session:
            session.add(Article(**article_data))
            try:
                session.commit()
            except IntegrityError:
                # SQLite enforces URL uniqueness even if two requests overlap.
                session.rollback()
                if session.query(Article.id).filter_by(url=article_data["url"]).first():
                    return False
                raise
        return True

    def get_articles(
        self,
        category: str | None = None,
        source: str | None = None,
        days: int | None = None,
        limit: int = 50,
    ) -> list[Article]:
        with SessionLocal() as session:
            query = session.query(Article)
            if category and category.lower() != "all":
                query = query.filter_by(category=category)
            if source and source.lower() not in ("all", "all sources"):
                query = query.filter_by(source=source)
            if days:
                query = query.filter(Article.published_date >= _publication_cutoff(days))
            return query.order_by(Article.published_date.desc()).limit(limit).all()

    def get_articles_by_ids(self, article_ids: list[int]) -> dict[int, Article]:
        with SessionLocal() as session:
            articles = session.query(Article).filter(Article.id.in_(article_ids)).all()
            return {article.id: article for article in articles}

    def get_recent_article_ids(self, days: int) -> list[int]:
        with SessionLocal() as session:
            rows = session.query(Article.id).filter(Article.published_date >= _publication_cutoff(days))
            return [article_id for (article_id,) in rows]

    def get_article_ids(self) -> list[int]:
        with SessionLocal() as session:
            return [article_id for (article_id,) in session.query(Article.id).order_by(Article.id)]

    def get_all_sources(self) -> list[str]:
        with SessionLocal() as session:
            return [source for (source,) in session.query(Article.source).distinct()]

    def get_article_count(self) -> int:
        with SessionLocal() as session:
            return session.query(Article).count()

    def get_category_counts(self) -> dict:
        with SessionLocal() as session:
            return dict(session.query(Article.category, func.count()).group_by(Article.category).all())

    def get_source_counts(self) -> dict:
        with SessionLocal() as session:
            return dict(session.query(Article.source, func.count()).group_by(Article.source).all())

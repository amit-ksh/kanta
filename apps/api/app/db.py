from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings


def make_engine(url: str):
    if not url.startswith("postgresql"):
        return create_engine(url, pool_pre_ping=True)
    # Small pool: Neon's free tier caps connections and suspends idle compute, so connections
    # are pre-pinged and recycled before the server drops them. prepare_threshold=None keeps
    # psycopg from server-side preparing statements, which Neon's pgbouncer pooler may reject.
    return create_engine(
        url, pool_pre_ping=True, pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow, pool_recycle=settings.db_pool_recycle_s,
        connect_args={"prepare_threshold": None},
    )


engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session

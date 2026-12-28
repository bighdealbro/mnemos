from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def normalize_db_url(db_url: str) -> str:
    """Normalize standard Postgres connection strings to SQLAlchemy psycopg v3 driver."""
    if db_url.startswith("postgres://"):
        return "postgresql+psycopg://" + db_url[len("postgres://") :]
    if db_url.startswith("postgresql://") and "+psycopg" not in db_url:
        return "postgresql+psycopg://" + db_url[len("postgresql://") :]
    return db_url


def _make_engine(db_url: str):
    normalized = normalize_db_url(db_url)
    connect_args = {}
    if normalized.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
    engine = create_engine(
        normalized,
        connect_args=connect_args,
        pool_pre_ping=True,
        future=True,
    )
    if normalized.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return engine


settings = get_settings()
engine = _make_engine(settings.supabase_db_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db() -> None:
    """Create tables automatically for local SQLite; hosted Postgres uses Supabase migrations."""
    if settings.is_postgres:
        return
    from app.models import entities  # noqa: F401

    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

"""SQLAlchemy engine creation, SQLite pragma setup, and FastAPI session dependency."""

from collections.abc import Generator
import logging
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def _is_sqlite(database_url: str) -> bool:
    return database_url.lower().startswith("sqlite")


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    """Create parent folder for file-based SQLite databases (e.g., backend/data/)."""
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        return
    raw_path = database_url[len(prefix) :]
    if not raw_path or raw_path == ":memory:":
        return
    Path(raw_path).parent.mkdir(parents=True, exist_ok=True)


def create_db_engine(database_url: str, *, echo: bool = False) -> Engine:
    """Create a portable SQLAlchemy engine configured safely for SQLite or PostgreSQL."""
    is_sqlite = _is_sqlite(database_url)
    if is_sqlite:
        _ensure_sqlite_parent_dir(database_url)
        engine = create_engine(
            database_url,
            echo=echo,
            future=True,
            connect_args={"check_same_thread": False},
        )
        is_memory = database_url.endswith(":memory:")

        @event.listens_for(engine, "connect")
        def _configure_sqlite_connection(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            # SQLite disables foreign key checks by default — turn them on for real integrity.
            cursor.execute("PRAGMA foreign_keys=ON")
            if not is_memory:
                # WAL improves concurrent reads while writing on local disk.
                cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

        return engine

    # PostgreSQL / Supabase path: pool_pre_ping avoids stale cloud connections.
    return create_engine(
        database_url,
        echo=echo,
        future=True,
        pool_pre_ping=True,
    )


def get_engine() -> Engine:
    """Return the singleton application database engine."""
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_db_engine(settings.resolved_database_url, echo=settings.sql_echo)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return the singleton session factory bound to the active engine."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped DB session per HTTP request."""
    session = get_session_factory()()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_database_connection() -> bool:
    """Run a lightweight SELECT 1 probe to verify the database is reachable."""
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        logger.warning("Database health check failed: %s", exc)
        return False


def dispose_engine() -> None:
    """Close pooled connections and reset module cache (used on shutdown and tests)."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None

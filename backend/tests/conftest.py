"""Pytest fixtures providing a completely isolated temporary SQLite test database.

Real development data under backend/data/kasazmi.db is NEVER touched by tests.
"""

from collections.abc import Generator
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.init_db import run_migrations
from app.db.session import create_db_engine, get_db
from app.main import app


@pytest.fixture()
def test_db_url(tmp_path: Path) -> str:
    """Return a unique temporary SQLite URL per test function."""
    db_file = tmp_path / "test_kasazmi.db"
    return f"sqlite:///{db_file.as_posix()}"


@pytest.fixture()
def test_engine(test_db_url: str) -> Generator[Engine, None, None]:
    """Run real Alembic migrations on a fresh temp DB and yield an engine with FKs enabled."""
    run_migrations(test_db_url)
    engine = create_db_engine(test_db_url)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def db_session(test_engine: Engine) -> Generator[Session, None, None]:
    """Provide an isolated SQLAlchemy session bound to the temporary test database."""
    factory = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def api_client(test_engine: Engine) -> Generator[TestClient, None, None]:
    """Return a FastAPI TestClient wired to the isolated temporary test database."""
    factory = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    def _override_get_db() -> Generator[Session, None, None]:
        session = factory()
        try:
            yield session
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)

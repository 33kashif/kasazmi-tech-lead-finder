"""Database initialization helper runnable via `python -m app.db.init_db`."""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.core.config import BACKEND_DIR, get_settings
from app.db.session import get_engine

logger = logging.getLogger(__name__)


def build_alembic_config(database_url: str | None = None) -> Config:
    """Create an Alembic Config pointing at backend/alembic.ini with dynamic DB URL."""
    ini_path: Path = BACKEND_DIR / "alembic.ini"
    alembic_cfg = Config(str(ini_path))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "app" / "db" / "migrations"))
    alembic_cfg.set_main_option(
        "sqlalchemy.url",
        database_url or get_settings().resolved_database_url,
    )
    return alembic_cfg


def run_migrations(database_url: str | None = None) -> None:
    """Apply all pending Alembic migrations up to `head`."""
    alembic_cfg = build_alembic_config(database_url)
    command.upgrade(alembic_cfg, "head")


def init_db() -> None:
    """Ensure database directory exists and apply latest Alembic migrations."""
    # Ensures parent directory is created for file-based SQLite before Alembic connects.
    get_engine()
    run_migrations()
    logger.info("Database initialized and migrated to latest schema.")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    init_db()

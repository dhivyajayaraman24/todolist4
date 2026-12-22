"""Shared async database connection, transactions and migrations."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from api.settings import Settings, get_settings

MIGRATIONS_PATH = Path(__file__).resolve().parents[1] / "migrations"
ALEMBIC_INI_PATH = Path(__file__).resolve().parents[1] / "alembic.ini"


class Database:
    """Own the SQLAlchemy engine and transaction helpers."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.engine = create_async_engine(
            settings.sqlalchemy_database_url,
            pool_pre_ping=True,
        )
        self.session_factory = async_sessionmaker(
            bind=self.engine,
            expire_on_commit=False,
        )

    async def initialize(self) -> None:
        """Apply all pending Alembic migrations."""
        async with self.engine.begin() as connection:
            await connection.run_sync(_run_migrations)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """Yield a session without automatically committing it."""
        async with self.session_factory() as session:
            yield session

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[AsyncSession]:
        """Yield a session in a commit-or-rollback transaction."""
        async with self.session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def dispose(self) -> None:
        """Dispose database connections."""
        await self.engine.dispose()


def _run_migrations(connection: Connection) -> None:
    """Run Alembic migrations using the active SQLAlchemy connection."""
    config = Config(str(ALEMBIC_INI_PATH))
    config.set_main_option("script_location", str(MIGRATIONS_PATH))
    config.attributes["connection"] = connection
    command.upgrade(config, "head")


_database: Database | None = None


def get_database() -> Database:
    """Return the process-wide database instance."""
    global _database
    if _database is None:
        _database = Database(get_settings())
    return _database


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency that provides a request-scoped session."""
    async with get_database().session() as session:
        yield session


async def initialize_database() -> None:
    """Initialize the configured database."""
    await get_database().initialize()

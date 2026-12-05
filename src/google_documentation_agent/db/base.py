"""SQLAlchemy async engine and session management."""

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import StaticPool

from google_documentation_agent.config import get_settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Base class for all ORM models."""


_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    """Return the process-wide async engine, creating it when necessary."""
    global _engine
    if _engine is None:
        settings = get_settings()
        engine_options: dict[str, Any] = {}
        connect_args: dict[str, Any] = {"timeout": settings.database_connect_timeout}

        if settings.database_url.startswith("sqlite"):
            engine_options.update(poolclass=StaticPool, connect_args={"check_same_thread": False})
        else:
            engine_options.update(
                pool_size=settings.database_pool_size,
                max_overflow=settings.database_max_overflow,
            )
            if settings.database_require_ssl:
                connect_args["ssl"] = True
            engine_options["connect_args"] = connect_args

        _engine = create_async_engine(settings.database_url, **engine_options)
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the process-wide async session factory."""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _session_factory


@asynccontextmanager
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield a transactional database session."""
    async with get_session_factory()() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_database(max_retries: int = 30, retry_delay: float = 2.0) -> None:
    """Create database tables, retrying while Cloud SQL becomes available."""
    from google_documentation_agent.db import models  # noqa: F401

    engine = get_engine()
    last_error: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            logger.info("Database schema initialized")
            return
        except Exception as error:
            last_error = error
            if attempt < max_retries:
                logger.warning("Database initialization attempt %d failed; retrying", attempt)
                await asyncio.sleep(retry_delay)
    raise RuntimeError("Database initialization failed") from last_error


async def close_database() -> None:
    """Dispose the process-wide engine and session factory."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None


def reset_database_for_tests() -> None:
    """Reset process-wide database objects between tests."""
    global _engine, _session_factory
    _engine = None
    _session_factory = None

"""Database utilities – engine creation and session handling."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from config import config
from utils import get_logger

logger = get_logger(__name__)

# --------------------------------------------------------------------------- #
# Engine creation
# --------------------------------------------------------------------------- #
def _make_engine() -> AsyncEngine:
    """Create an async SQLAlchemy engine from the configuration."""
    try:
        # SQLAlchemy 2.0 supports async URLs (e.g., sqlite+aiosqlite://)
        # If a sync URL is provided, we automatically convert it.
        url = config.db_url
        if url.startswith("sqlite://") and "aiosqlite" not in url:
            url = url.replace("sqlite://", "sqlite+aiosqlite://")
        engine = create_async_engine(url, echo=False, future=True)
        logger.debug("Created async engine for URL %s", url)
        return engine
    except Exception as exc:
        logger.exception("Failed to create database engine")
        raise RuntimeError("Database engine creation failed") from exc


engine: AsyncEngine = _make_engine()
AsyncSessionLocal = sessionmaker(
    bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
)


# --------------------------------------------------------------------------- #
# Async session context manager
# --------------------------------------------------------------------------- #
@asynccontextmanager
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Provide a transactional async session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
            logger.debug("Session committed successfully")
        except Exception:
            await session.rollback()
            logger.exception("Session rollback due to exception")
            raise
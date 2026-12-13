"""Async engine and session factory (connection pooling via SQLAlchemy QueuePool)."""
from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ..core.config import get_settings

_engine = None
_factory: async_sessionmaker[AsyncSession] | None = None


def init_engine(url: str | None = None):
    global _engine, _factory
    _engine = create_async_engine(url or get_settings().database_url, pool_size=10, max_overflow=10,
                                  pool_pre_ping=True, pool_recycle=1800)
    _factory = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


def get_engine():
    if _engine is None:
        init_engine()
    return _engine


def session_factory() -> async_sessionmaker[AsyncSession]:
    if _factory is None:
        init_engine()
    if _factory is None:
        raise RuntimeError("database session factory not initialised")
    return _factory


async def get_db() -> AsyncIterator[AsyncSession]:
    async with session_factory()() as s:
        yield s


async def dispose_engine():
    global _engine, _factory
    if _engine is not None:
        await _engine.dispose()
    _engine, _factory = None, None

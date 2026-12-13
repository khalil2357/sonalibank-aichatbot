"""Alembic environment: URL comes from application settings (or SBL_ALEMBIC_URL), never from alembic.ini."""
import asyncio
import os
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import get_settings  # noqa: E402
from app.db.models import Base  # noqa: E402

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name, disable_existing_loggers=False)
target_metadata = Base.metadata
URL = os.environ.get("SBL_ALEMBIC_URL") or get_settings().database_url


def run_offline():
    context.configure(url=URL, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def _do(conn):
    context.configure(connection=conn, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_online():
    eng = create_async_engine(URL)
    async with eng.connect() as conn:
        await conn.run_sync(_do)
    await eng.dispose()


if context.is_offline_mode():
    run_offline()
else:
    asyncio.run(run_online())

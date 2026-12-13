"""Shared test configuration.

Every test process is pointed at isolated resources BEFORE application modules read their settings:
PostgreSQL database `sbl_test`, Redis logical DB 15, Qdrant alias `sbl_test_kb` and a temporary data directory.
The development/production knowledge base is never read or modified by tests.
"""
from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import tempfile

from dotenv import dotenv_values

ROOT = pathlib.Path(__file__).resolve().parents[1]
_env = dotenv_values(ROOT / ".env")
TEST_DB = os.environ.get("TEST_DATABASE_URL") or _env.get("TEST_DATABASE_URL")
TEST_DATA_DIR = pathlib.Path(tempfile.mkdtemp(prefix="sbl-test-data-"))
TEST_ALIAS = "sbl_test_kb"

if TEST_DB:
    os.environ["DATABASE_URL"] = TEST_DB
os.environ.update({
    "REDIS_URL": "redis://localhost:6379/15",
    "QDRANT_COLLECTION_ALIAS": TEST_ALIAS,
    "DATA_DIR": str(TEST_DATA_DIR),
    "RERANKER_ENABLED": os.environ.get("TEST_RERANKER", "false"),  # cross-encoder covered by the live evaluation
    "APP_ENV": "test",
    "LOG_LEVEL": "WARNING",
    "COOKIE_SECURE": "false",
    "TRUSTED_PROXIES": "10.0.0.1",
})

import pytest  # noqa: E402

UNTRUSTED_CLIENT = ("203.0.113.7", 50000)  # TEST-NET-3: not a trusted proxy


# --------------------------------------------------------------------------- infrastructure probes
def _probe() -> dict[str, str | None]:
    import httpx
    import redis
    out: dict[str, str | None] = {}
    try:
        import asyncio

        import asyncpg

        async def pg():
            c = await asyncpg.connect(TEST_DB.replace("+asyncpg", ""), timeout=3)
            await c.close()
        asyncio.run(pg())
        out["postgres"] = None
    except Exception as e:
        out["postgres"] = f"PostgreSQL test database unavailable: {type(e).__name__}"
    try:
        redis.Redis.from_url(os.environ["REDIS_URL"], socket_timeout=2).ping()
        out["redis"] = None
    except Exception as e:
        out["redis"] = f"Redis unavailable: {type(e).__name__}"
    for name, url in (("qdrant", "http://localhost:6333/healthz"), ("ollama", "http://localhost:11434/api/version")):
        try:
            httpx.get(url, timeout=3).raise_for_status()
            out[name] = None
        except Exception as e:
            out[name] = f"{name} unavailable: {type(e).__name__}"
    return out


@pytest.fixture(scope="session")
def infra() -> dict[str, str | None]:
    return _probe()


@pytest.fixture(scope="session")
def need_stack(infra):
    missing = [v for k, v in infra.items() if v and k in ("postgres", "redis", "qdrant")]
    if not TEST_DB or missing:
        pytest.skip("; ".join(missing) or "TEST_DATABASE_URL not configured")


@pytest.fixture(scope="session")
def need_ollama(infra):
    if infra.get("ollama"):
        pytest.skip(infra["ollama"])


@pytest.fixture(scope="session")
def migrated(need_stack):
    """Apply migrations to an EMPTY test database (downgrade to base first), proving they run from scratch."""
    env = {**os.environ, "SBL_ALEMBIC_URL": TEST_DB}
    alembic = [sys.executable, "-m", "alembic"]
    for args in (["downgrade", "base"], ["upgrade", "head"]):
        r = subprocess.run(alembic + args, cwd=ROOT / "backend", env=env, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-2000:]
    return True


# --------------------------------------------------------------------------- application
@pytest.fixture(scope="session")
async def app(migrated):
    from app.main import create_app
    application = create_app(warm_up=False)
    async with application.router.lifespan_context(application):
        yield application


@pytest.fixture
async def clean(app):
    """Empty every table, the test Redis DB and the test Qdrant collections before a test."""
    from qdrant_client import AsyncQdrantClient
    from sqlalchemy import text

    from app.core.cache import get_redis
    from app.db.session import session_factory
    async with session_factory()() as db:
        tables = (await db.execute(text(
            "SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename <> 'alembic_version'"))).scalars().all()
        await db.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))
        await db.commit()
    r = get_redis()
    if r is not None:
        await r.flushdb()
    q = AsyncQdrantClient(url="http://localhost:6333")
    for c in (await q.get_collections()).collections:
        if c.name.startswith(TEST_ALIAS):
            await q.delete_collection(c.name)
    await q.close()
    await app.state.services.store.ensure()
    yield


@pytest.fixture
async def client(app, clean):
    import httpx
    transport = httpx.ASGITransport(app=app, client=UNTRUSTED_CLIENT)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=300) as c:
        yield c


@pytest.fixture
async def make_client(app, clean):
    """Factory for additional independent clients (separate cookie jars = separate sessions)."""
    import httpx
    made = []

    def _make(ip: tuple[str, int] = UNTRUSTED_CLIENT):
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=ip), base_url="http://testserver",
                              timeout=300)
        made.append(c)
        return c
    yield _make
    for c in made:
        await c.aclose()


# --------------------------------------------------------------------------- admin helpers
PASSWORD = "Test-Passw0rd-Long"


@pytest.fixture
def create_admin(clean):
    async def _create(username: str, role: str = "super_admin"):
        from app.db.models import Role
        from app.db.session import session_factory
        from app.services.auth_service import create_user
        async with session_factory()() as db:
            await create_user(db, username, PASSWORD, Role(role))
            await db.commit()
        return username
    return _create


async def login(c, username: str) -> dict[str, str]:
    r = await c.post("/api/v1/auth/login", json={"username": username, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"X-CSRF-Token": c.cookies.get("sbl_csrf")}


def make_pdf(text: str) -> bytes:
    """A small text PDF (Helvetica) for upload tests."""
    import pymupdf
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(50, 50, 545, 800), text, fontsize=11)
    return doc.tobytes()

"""FastAPI application factory. Public routers and admin routers have separate dependency chains (SRS 3.3)."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.responses import Response

from .api.routes import admin, auth, chat, collections, directory, documents, health, indexing, knowledge, sources
from .core.cache import close_redis
from .core.config import Settings, get_settings
from .core.errors import AppError, install_error_handlers
from .core.logging import setup_logging
from .db.session import dispose_engine, init_engine
from .llm.ollama import OllamaClient
from .rag.reranker import Reranker
from .rag.retriever import Retriever
from .rag.vector_store import VectorStore
from .security.middleware import BodySizeLimitMiddleware, SecurityHeadersMiddleware
from .services.chat_service import ChatService

log = logging.getLogger("app")


@dataclass
class Services:
    settings: Settings
    llm: OllamaClient
    store: VectorStore
    reranker: Reranker
    retriever: Retriever
    chat: ChatService


def build_services(settings: Settings) -> Services:
    llm, store = OllamaClient(settings), VectorStore(settings)
    reranker = Reranker()
    retriever = Retriever(llm, store, reranker)
    return Services(settings, llm, store, reranker, retriever, ChatService(llm, retriever))


async def _retention_loop(days: int):
    """Daily purge of chat transcripts older than the retention period (NFR-SEC-14)."""
    from sqlalchemy import text as sql
    from .db.session import session_factory
    while True:
        try:
            async with session_factory()() as db:
                await db.execute(sql("DELETE FROM conversations WHERE updated_at < now() - make_interval(days => :d)"),
                                 {"d": days})
                await db.commit()
        except Exception:
            log.warning("retention purge failed")
        await asyncio.sleep(86400)


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = app.state.settings
    init_engine()
    svc = app.state.services
    try:
        await svc.store.ensure()
    except Exception:
        log.warning("qdrant not reachable at startup")
    if app.state.warm_up:
        asyncio.get_running_loop().create_task(svc.llm.warm_up())  # model warm-up (AI-06)
        asyncio.get_running_loop().run_in_executor(None, svc.reranker.warm_up)
    task = asyncio.get_running_loop().create_task(_retention_loop(s.chat_retention_days))
    yield
    task.cancel()
    await svc.llm.aclose()
    await close_redis()
    await dispose_engine()


def create_app(settings: Settings | None = None, services: Services | None = None, warm_up: bool = True) -> FastAPI:
    s = settings or get_settings()
    setup_logging(s.log_level)
    docs = s.enable_api_docs and not s.is_production
    app = FastAPI(title=f"{s.app_name} API", version="1.0.0", lifespan=lifespan,
                  docs_url="/api/v1/docs" if docs else None, redoc_url="/api/v1/redoc" if docs else None,
                  openapi_url="/api/v1/openapi.json" if docs else None)
    app.state.settings, app.state.warm_up = s, warm_up
    app.state.services = services or build_services(s)
    install_error_handlers(app)
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_credentials=True,
                       allow_methods=["GET", "POST", "PATCH", "DELETE"],
                       allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID"], max_age=600)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(BodySizeLimitMiddleware)
    for r in (health, chat, directory, auth, documents, knowledge, sources, collections, indexing, admin):
        app.include_router(r.router)

    @app.get("/metrics", include_in_schema=False)
    async def metrics(request: Request):
        # internal only: Nginx does not route /metrics; additionally refuse non-private peers
        host = request.client.host if request.client else ""
        if not (host.startswith(("127.", "10.", "172.", "192.168.")) or host in ("::1", "testclient")):
            raise AppError(404, "not_found", "Not found")
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()

"""Liveness and readiness (NFR-AVL-02)."""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.cache import redis_ok
from ...db.session import get_db

router = APIRouter(prefix="/api/v1/health", tags=["health"])


@router.get("")
async def live():
    return {"status": "ok"}


@router.get("/ready")
async def ready(request: Request, db: AsyncSession = Depends(get_db)):
    svc = request.app.state.services
    checks = {}
    try:
        await db.execute(text("SELECT 1"))
        checks["postgres"] = "ok"
    except Exception:
        checks["postgres"] = "down"
    checks["redis"] = "ok" if await redis_ok() else "down"
    checks["qdrant"] = "ok" if await svc.store.health() else "down"
    checks["ollama"] = "ok" if await svc.llm.health() else "down"
    checks["reranker"] = "ok" if svc.reranker.available else "disabled"
    critical = all(checks[k] == "ok" for k in ("postgres", "qdrant", "ollama"))
    body = {"status": "ok" if critical and checks["redis"] == "ok" else ("degraded" if critical else "down"),
            "checks": checks}
    return JSONResponse(body, status_code=200 if critical else 503)

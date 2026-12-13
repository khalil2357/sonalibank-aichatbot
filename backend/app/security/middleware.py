"""Request ID, structured access log, security headers and body-size limits (NFR-SEC-02/07, NFR-OBS-01)."""
import logging
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from ..core import metrics
from ..core.config import get_settings
from ..core.logging import log_event, request_id_var

log = logging.getLogger("access")
PUBLIC_BODY_LIMIT = 16 * 1024


def _csp() -> str:
    return ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "font-src 'self' data:; connect-src 'self'; frame-ancestors 'self' https://www.sonalibank.com.bd; "
            "base-uri 'none'; form-action 'self'; object-src 'none'")


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("x-request-id", "")
        rid = rid if (rid and len(rid) <= 64 and rid.replace("-", "").isalnum()) else uuid.uuid4().hex
        token = request_id_var.set(rid)
        start = time.perf_counter()
        route = request.url.path
        try:
            response: Response = await call_next(request)
        finally:
            request_id_var.reset(token)
        dur = time.perf_counter() - start
        tmpl = request.scope.get("route").path if request.scope.get("route") is not None else "unmatched"
        metrics.REQUESTS.labels(request.method, tmpl, response.status_code).inc()
        metrics.LATENCY.labels(tmpl).observe(dur)
        token = request_id_var.set(rid)
        log_event(log, "request", method=request.method, route=route, status=response.status_code,
                  duration_ms=round(dur * 1000, 1))
        request_id_var.reset(token)
        h = response.headers
        h["X-Request-ID"] = rid
        h["X-Content-Type-Options"] = "nosniff"
        h["Referrer-Policy"] = "strict-origin-when-cross-origin"
        h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
        h["Cross-Origin-Opener-Policy"] = "same-origin"
        h["X-Frame-Options"] = "SAMEORIGIN"
        h["Content-Security-Policy"] = _csp() if not route.startswith(("/api/v1/docs", "/api/v1/redoc")) else \
            _csp().replace("script-src 'self'", "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net") \
                  .replace("style-src 'self' 'unsafe-inline'", "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net") \
                  .replace("img-src 'self' data:", "img-src 'self' data: https://fastapi.tiangolo.com")
        if route.startswith("/api/"):
            h.setdefault("Cache-Control", "no-store")
        if get_settings().cookie_secure:
            h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response


class BodySizeLimitMiddleware:
    """Rejects bodies over the limit using Content-Length and by counting streamed bytes."""

    def __init__(self, app: ASGIApp):
        self.app = app

    def _limit(self, path: str) -> int:
        if path.endswith("/documents/upload") or path.endswith("/knowledge/import"):
            return get_settings().max_upload_mb * 1024 * 1024
        return PUBLIC_BODY_LIMIT if not path.startswith("/api/v1/documents") else 256 * 1024

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = self._limit(scope["path"])
        for k, v in scope.get("headers", []):
            if k == b"content-length" and v.isdigit() and int(v) > limit:
                return await self._reject(scope, receive, send)
        received = 0

        async def limited_receive():
            nonlocal received
            msg = await receive()
            if msg["type"] == "http.request":
                received += len(msg.get("body", b""))
                if received > limit:
                    raise _TooLarge()
            return msg
        try:
            await self.app(scope, limited_receive, send)
        except _TooLarge:
            await self._reject(scope, receive, send)

    async def _reject(self, scope, receive, send):
        resp = JSONResponse({"error": {"code": "payload_too_large", "message": "Request body too large",
                                       "request_id": request_id_var.get()}}, status_code=413)
        await resp(scope, receive, send)


class _TooLarge(Exception):
    pass

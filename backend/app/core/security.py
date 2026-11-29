from __future__ import annotations

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.config import Settings

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _hostname(host_header: str) -> str:
    if not host_header:
        return ""
    host = host_header.strip().lower()
    if host.startswith("["):
        end = host.find("]")
        return host[1:end] if end > 0 else host
    if ":" in host:
        return host.split(":", 1)[0]
    return host


class LocalSecurityMiddleware:
    """Reject unexpected Host headers and cross-site state-changing requests."""

    def __init__(self, app: ASGIApp, settings: Settings):
        self.app = app
        self.settings = settings
        self.allowed_hosts = settings.allowed_hosts
        self.allowed_origins = set(settings.allowed_origins)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        hostname = _hostname(headers.get("host", ""))
        if hostname not in self.allowed_hosts:
            await self._reject(scope, receive, send, 400, "unexpected Host header")
            return

        origin = headers.get("origin")
        if scope["type"] == "websocket":
            if origin and origin not in self.allowed_origins:
                await self._reject(scope, receive, send, 1008, "invalid origin")
                return
        elif scope.get("method", "").upper() in UNSAFE_METHODS and origin:
            if origin not in self.allowed_origins:
                await self._reject(scope, receive, send, 403, "origin not allowed")
                return

        await self.app(scope, receive, send)

    async def _reject(
        self, scope: Scope, receive: Receive, send: Send, status: int, detail: str
    ) -> None:
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": status, "reason": detail})
            return
        response = JSONResponse(
            {"detail": detail, "code": "request_rejected"}, status_code=status
        )
        await response(scope, receive, send)

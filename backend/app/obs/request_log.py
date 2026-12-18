"""Request timing middleware: writes one `request_logs` row per API request (100% sampled; it's a demo).

The DB insert runs as a fire-and-forget task so telemetry never slows the response.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.db.models import RequestLog

log = logging.getLogger("chesterton.obs")

_SKIP = {"/api/health", "/api/openapi.json", "/api/docs", "/api/docs/oauth2-redirect"}
_pending: set[asyncio.Task[None]] = set()


async def _write(row: RequestLog) -> None:
    try:
        from app.db.session import get_sessionmaker

        async with get_sessionmaker()() as session, session.begin():
            session.add(row)
    except Exception:  # telemetry must never break the app
        log.debug("request log write failed", exc_info=True)


class RequestTimingMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith("/api") or scope["path"] in _SKIP:
            await self.app(scope, receive, send)
            return

        start = time.perf_counter()
        status_code = 500

        async def _send(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
            await send(message)

        try:
            await self.app(scope, receive, _send)
        finally:
            duration_ms = int((time.perf_counter() - start) * 1000)
            route = scope.get("route")
            path_template = getattr(route, "path", None) or scope["path"]
            state = scope.get("state") or {}
            row = RequestLog(
                id=uuid.uuid4().hex,
                route=path_template,
                method=scope["method"],
                status_code=status_code,
                duration_ms=duration_ms,
                user_id=state.get("user_id"),
                trace_id=state.get("trace_id"),
            )
            task = asyncio.create_task(_write(row))
            _pending.add(task)
            task.add_done_callback(_pending.discard)

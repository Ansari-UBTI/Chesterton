"""Traces and spans for AI features (rows in `traces` / `spans`), written off the request path.

    async with start_trace("ai.justification_check", user_id) as t:
        async with span("retrieval", "retrieval", {"k": 6}):
            ...

The current trace and span live in context variables so nested calls (the AI client) attach automatically.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.db.models import LlmCall, Span, Trace

log = logging.getLogger("chesterton.obs")

SPAN_KINDS = frozenset({"http", "db", "llm", "embedding", "retrieval", "graph", "tool", "internal"})


@dataclass
class TraceState:
    id: str
    name: str
    user_id: str | None
    started_at: datetime
    t0: float
    spans: list[Span] = field(default_factory=list)
    llm_calls: list[LlmCall] = field(default_factory=list)
    status: str = "ok"
    error: str | None = None


_trace: ContextVar[TraceState | None] = ContextVar("chesterton_trace", default=None)
_span: ContextVar[str | None] = ContextVar("chesterton_span", default=None)
_pending: set[asyncio.Task[None]] = set()


def new_id() -> str:
    return uuid.uuid4().hex


def current_trace() -> TraceState | None:
    return _trace.get()


def current_span_id() -> str | None:
    return _span.get()


async def _persist(trace: Trace, spans: list[Span], calls: list[LlmCall]) -> None:
    try:
        from app.db.session import get_sessionmaker

        async with get_sessionmaker()() as session, session.begin():
            session.add(trace)
            await session.flush()
            session.add_all(spans)
            session.add_all(calls)
    except Exception:  # telemetry must never break the app
        log.warning("trace write failed", exc_info=True)


def _schedule(coro: Any) -> None:
    task = asyncio.create_task(coro)
    _pending.add(task)
    task.add_done_callback(_pending.discard)


async def flush_pending() -> None:
    """Wait for queued telemetry writes (tests and scripts)."""
    if _pending:
        await asyncio.gather(*list(_pending), return_exceptions=True)


@asynccontextmanager
async def start_trace(name: str, user_id: str | None) -> AsyncIterator[TraceState]:
    """Root trace (+ root span). Nested traces join the outer one instead of starting a new one."""
    outer = _trace.get()
    if outer is not None:
        async with span(name, "internal"):
            yield outer
        return
    state = TraceState(new_id(), name, user_id, datetime.now(UTC), time.perf_counter())
    token = _trace.set(state)
    try:
        async with span(name, "internal"):
            yield state
    except Exception as exc:
        state.status, state.error = "error", f"{type(exc).__name__}: {exc}"[:2000]
        raise
    finally:
        _trace.reset(token)
        duration = int((time.perf_counter() - state.t0) * 1000)
        row = Trace(
            id=state.id,
            name=state.name,
            user_id=state.user_id,
            started_at=state.started_at,
            duration_ms=duration,
            status=state.status,
            error=state.error,
        )
        _schedule(_persist(row, state.spans, state.llm_calls))


@asynccontextmanager
async def span(name: str, kind: str, attributes: dict[str, Any] | None = None) -> AsyncIterator[dict[str, Any]]:
    """Child span of the current span. Yields a mutable attribute dict callers can enrich."""
    state = _trace.get()
    attrs: dict[str, Any] = dict(attributes or {})
    if state is None:
        yield attrs
        return
    span_id = new_id()
    parent = _span.get()
    token = _span.set(span_id)
    started = datetime.now(UTC)
    t0 = time.perf_counter()
    status = "ok"
    try:
        yield attrs
    except Exception as exc:
        status = "error"
        attrs["error"] = f"{type(exc).__name__}: {exc}"[:500]
        raise
    finally:
        _span.reset(token)
        state.spans.append(
            Span(
                id=span_id,
                trace_id=state.id,
                parent_id=parent,
                name=name,
                kind=kind if kind in SPAN_KINDS else "internal",
                started_at=started,
                duration_ms=int((time.perf_counter() - t0) * 1000),
                attributes=attrs or None,
                status=status,
            )
        )


def record_llm_call(call: LlmCall) -> None:
    """Attach an `llm_calls` row to the current trace, or write it on its own."""
    state = _trace.get()
    if state is not None:
        call.trace_id = state.id
        state.llm_calls.append(call)
        return

    async def _write() -> None:
        try:
            from app.db.session import get_sessionmaker

            async with get_sessionmaker()() as session, session.begin():
                session.add(call)
        except Exception:
            log.warning("llm call write failed", exc_info=True)

    _schedule(_write())

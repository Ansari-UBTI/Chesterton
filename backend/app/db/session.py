"""Async SQLAlchemy engine + session dependency (Neon pooled Postgres via asyncpg)."""

from __future__ import annotations

import ssl
import uuid
from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings
from app.errors import ServiceUnavailable

# libpq-only query params that asyncpg does not understand.
_LIBPQ_ONLY = {"sslmode", "channel_binding", "options", "sslrootcert", "sslcert", "sslkey"}


def normalize_database_url(url: str) -> tuple[str, dict[str, Any]]:
    """Turn a Neon/libpq URL into an asyncpg SQLAlchemy URL + connect_args.

    `sslmode=require` becomes an SSL context; pgbouncer-safe statement settings are added
    because Neon's pooled endpoint runs PgBouncer in transaction mode.
    """
    parts = urlsplit(url)
    scheme = "postgresql+asyncpg"
    query = dict(parse_qsl(parts.query))
    sslmode = query.get("sslmode", "")
    kept = {k: v for k, v in query.items() if k not in _LIBPQ_ONLY}
    clean = urlunsplit((scheme, parts.netloc, parts.path, urlencode(kept), parts.fragment))

    connect_args: dict[str, Any] = {
        "statement_cache_size": 0,
        "prepared_statement_name_func": lambda: f"__asyncpg_{uuid.uuid4().hex}__",
    }
    if sslmode in {"require", "verify-ca", "verify-full"}:
        ctx = ssl.create_default_context()
        if sslmode == "require":
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        connect_args["ssl"] = ctx
    return clean, connect_args


@lru_cache
def get_engine() -> AsyncEngine:
    settings = get_settings()
    if not settings.database_url or "<" in settings.database_url or "USER:PASSWORD" in settings.database_url:
        raise ServiceUnavailable(
            "Database is not configured. Set DATABASE_URL (your Neon pooled connection string) in backend/.env."
        )
    url, connect_args = normalize_database_url(settings.database_url)
    return create_async_engine(
        url,
        connect_args=connect_args,
        pool_size=5,
        max_overflow=5,
        pool_pre_ping=True,
        pool_recycle=300,
    )


@lru_cache
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session

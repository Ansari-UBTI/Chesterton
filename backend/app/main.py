"""Chesterton API (FastAPI)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import admin, admin_time, ai, auth_config, dashboard, explore, inbox, me, reports, rules
from app.api.schemas import HealthOut
from app.config import get_settings
from app.errors import ProblemError, install_error_handlers
from app.obs.request_log import RequestTimingMiddleware

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    if settings.auto_migrate:
        try:
            from app.db.migrate import apply_migrations
            from app.db.session import get_engine

            await apply_migrations(get_engine())
        except ProblemError:
            pass  # database not configured: /api/health reports it
        except Exception:
            logging.getLogger("chesterton").warning("Could not apply migrations at startup", exc_info=True)
    yield
    try:
        from app.db.session import get_engine

        await get_engine().dispose()
    except ProblemError:
        pass


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Chesterton API",
        version="0.1.0",
        description="Every rule is a fence. Find out why it's there, or let it go. (Demo data only.)",
        openapi_url="/api/openapi.json",
        docs_url=None if settings.is_production else "/api/docs",
        redoc_url=None,
        lifespan=lifespan,
    )
    install_error_handlers(app)

    app.add_middleware(RequestTimingMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept"],
    )

    @app.get("/api/health", response_model=HealthOut, tags=["health"])
    async def health() -> HealthOut:
        db: str = "unconfigured"
        try:
            from app.db.session import get_engine

            async with get_engine().connect() as conn:
                seeded = await conn.scalar(
                    text("SELECT to_regclass('public.app_settings') IS NOT NULL AND EXISTS (SELECT 1 FROM users)")
                )
            db = "ok" if seeded else "unseeded"
        except ProblemError:
            db = "unconfigured"
        except Exception:
            db = "error"
        if settings.entra_configured:
            auth = "entra+test" if settings.test_login_enabled else "entra"
        else:
            auth = "test" if settings.test_login_enabled else "unconfigured"
        return HealthOut.model_validate(
            {
                "status": "ok",
                "database": db,
                "ai": "configured" if settings.ai_configured else "unconfigured",
                "auth": auth,
            }
        )

    app.include_router(auth_config.router)
    app.include_router(me.router)
    app.include_router(rules.router)
    app.include_router(reports.router)
    app.include_router(dashboard.router)
    app.include_router(inbox.router)
    app.include_router(admin_time.router)
    app.include_router(ai.router)
    app.include_router(explore.router)
    app.include_router(admin.router)
    return app


app = create_app()

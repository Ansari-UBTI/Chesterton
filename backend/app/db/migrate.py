"""Apply additive SQL migrations in `app/db/migrations/` (never drops or recreates tables).

    uv run python -m app.db.migrate

`db/chesterton_neon.sql` creates and seeds the schema; these files only add to it. Each file is idempotent
(`IF NOT EXISTS`) and recorded in `schema_migrations`. The API also applies them at startup.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

log = logging.getLogger("chesterton.migrate")
MIGRATIONS_DIR = Path(__file__).with_name("migrations")


def migration_files() -> list[Path]:
    return sorted(MIGRATIONS_DIR.glob("*.sql"))


def _statements(sql: str) -> list[str]:
    lines = [line for line in sql.splitlines() if not line.strip().startswith("--")]
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]


async def apply_migrations(engine: AsyncEngine) -> list[str]:
    """Run every migration file. They are idempotent, so this also repairs a database that was re-seeded
    from `db/chesterton_neon.sql` after the migration was first recorded."""
    applied: list[str] = []
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS schema_migrations "
                "(name TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
            )
        )
        for path in migration_files():
            for statement in _statements(path.read_text(encoding="utf-8")):
                await conn.execute(text(statement))
            await conn.execute(
                text("INSERT INTO schema_migrations (name) VALUES (:n) ON CONFLICT (name) DO NOTHING"), {"n": path.name}
            )
            applied.append(path.name)
    log.info("Migrations up to date: %s", ", ".join(applied) or "none")
    return applied


async def _main() -> None:
    from app.db.session import get_engine

    engine = get_engine()
    try:
        applied = await apply_migrations(engine)
        print("Applied:", ", ".join(applied) if applied else "nothing")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(_main())

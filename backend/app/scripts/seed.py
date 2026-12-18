"""Load db/chesterton_neon.sql (schema + demo seed data) into the database in DATABASE_URL.

    uv run python -m app.scripts.seed            # refuses if the database already has rules
    uv run python -m app.scripts.seed --force    # DROPS and recreates every Chesterton table

Use this when the Neon SQL Editor stops part-way through the file. The SQL file is the source of truth;
this script only runs it, as one script, over the same connection settings the app uses.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from typing import Any

import asyncpg  # type: ignore[import-untyped]

from app.config import BACKEND_DIR, get_settings
from app.db.session import normalize_database_url

SQL_FILE = BACKEND_DIR.parent / "db" / "chesterton_neon.sql"


async def _count(conn: Any, table: str) -> int | None:
    exists = await conn.fetchval("SELECT to_regclass($1) IS NOT NULL", f"public.{table}")
    if not exists:
        return None
    return int(await conn.fetchval(f"SELECT COUNT(*) FROM {table}"))


async def main(force: bool) -> int:
    settings = get_settings()
    if not settings.database_url or "<" in settings.database_url:
        print("DATABASE_URL is not set in backend/.env", file=sys.stderr)
        return 2
    url, connect_args = normalize_database_url(settings.database_url)
    dsn = url.replace("postgresql+asyncpg://", "postgresql://", 1)
    conn = await asyncpg.connect(
        dsn, ssl=connect_args.get("ssl"), statement_cache_size=0, timeout=60, command_timeout=300
    )
    try:
        rules = await _count(conn, "rules")
        if rules and not force:
            print(f"The database already has {rules} rules. Re-run with --force to DROP and re-seed.", file=sys.stderr)
            return 1
        print(f"Running {SQL_FILE.name} ...")
        await conn.execute(SQL_FILE.read_text(encoding="utf-8"))
        print("Done. Row counts:")
        for table in ("users", "buildings", "tenants", "rules", "quotes", "policies", "claims", "cost_reports"):
            print(f"  {table:13} {await _count(conn, table)}")
        print(f"  {'documents':13} {await _count(conn, 'documents')}")
        print(f"  {'app_settings':13} {await _count(conn, 'app_settings')}")
    finally:
        await conn.close()

    from app.db.migrate import apply_migrations
    from app.db.session import get_engine

    engine = get_engine()
    try:
        print("Migrations:", ", ".join(await apply_migrations(engine)) or "none")
    finally:
        await engine.dispose()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--force", action="store_true", help="drop and re-seed even if data exists")
    raise SystemExit(asyncio.run(main(parser.parse_args().force)))

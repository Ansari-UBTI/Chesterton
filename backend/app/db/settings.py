"""App settings stored in `app_settings`. Business "today" lives here, never `date.today()`."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AppSetting

SIMULATED_TODAY = "simulated_today"
EXPIRING_WINDOW_DAYS = "expiring_window_days"
USD_INR_RATE = "usd_inr_rate"
DEMO_SEED_DATE = "demo_seed_date"

DEFAULT_TODAY = date(2026, 12, 18)
DEFAULT_WINDOW_DAYS = 30


async def get_setting(session: AsyncSession, key: str) -> str | None:
    return await session.scalar(select(AppSetting.value).where(AppSetting.key == key))


async def get_today(session: AsyncSession) -> date:
    """The simulated business date (`app_settings.simulated_today`)."""
    raw = await get_setting(session, SIMULATED_TODAY)
    return date.fromisoformat(raw) if raw else DEFAULT_TODAY


async def get_expiring_window_days(session: AsyncSession) -> int:
    raw = await get_setting(session, EXPIRING_WINDOW_DAYS)
    try:
        return int(raw) if raw else DEFAULT_WINDOW_DAYS
    except ValueError:
        return DEFAULT_WINDOW_DAYS


async def get_usd_inr_rate(session: AsyncSession) -> float | None:
    raw = await get_setting(session, USD_INR_RATE)
    try:
        return float(raw) if raw else None
    except ValueError:
        return None

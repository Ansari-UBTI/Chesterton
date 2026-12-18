"""Calendar helpers for business dates (always explicit, never the wall clock)."""

from __future__ import annotations

import calendar
from datetime import date

DAYS_PER_MONTH = 30.44
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def add_months(d: date, months: int) -> date:
    """Same day `months` later, clamped to the end of shorter months (31 Jan + 1 → 28/29 Feb)."""
    index = d.month - 1 + months
    year, month = d.year + index // 12, index % 12 + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def months_between(start: date, end: date) -> float:
    """Fractional months (days / 30.44); 0 when `end` is not after `start`."""
    return max(0, (end - start).days) / DAYS_PER_MONTH


def fmt_date(d: date) -> str:
    """'2026-12-31' → '31 Dec 2026' (UI wording)."""
    return f"{d.day} {_MONTHS[d.month - 1]} {d.year}"


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"

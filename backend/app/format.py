"""INR formatting for server-generated text (mirrors frontend `formatINR()`)."""

from __future__ import annotations

LAKH = 100_000
CRORE = 10_000_000


def _trim(n: float) -> str:
    return f"{n:.1f}".rstrip("0").rstrip(".")


def _group_indian(n: int) -> str:
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts: list[str] = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


def format_inr(value: float | int | None, *, compact: bool = True) -> str:
    """₹1,25,000 · ₹4.2 L · ₹12.5 Cr."""
    if value is None:
        return "–"
    sign = "−" if value < 0 else ""
    v = abs(float(value))
    if compact and v >= CRORE:
        return f"{sign}₹{_trim(v / CRORE)} Cr"
    if compact and v >= LAKH:
        return f"{sign}₹{_trim(v / LAKH)} L"
    return f"{sign}₹{_group_indian(round(v))}"

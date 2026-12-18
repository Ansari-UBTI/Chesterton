"""LLM cost from `model_pricing` (USD per 1M tokens; NULL price → NULL cost, "pricing not set")."""

from __future__ import annotations

import time
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select

from app.db.models import ModelPricing


@dataclass(frozen=True)
class Price:
    input: float | None
    cached: float | None
    output: float | None


def cost_usd(price: Price | None, input_tokens: int, cached_tokens: int, output_tokens: int) -> float | None:
    """in/1e6 × input + cached/1e6 × cached + out/1e6 × output. Cached tokens are part of the prompt
    tokens, so they are billed at the cached rate instead of the input rate. Reasoning tokens are already
    included in output tokens."""
    if price is None or price.input is None or price.output is None:
        return None
    cached_rate = price.cached if price.cached is not None else price.input
    uncached = max(0, input_tokens - cached_tokens)
    return round(
        uncached / 1e6 * price.input + cached_tokens / 1e6 * cached_rate + output_tokens / 1e6 * price.output, 6
    )


_cache: dict[str, Price | None] = {}
_cache_at = 0.0
_TTL = 60.0


def _f(v: Decimal | None) -> float | None:
    return float(v) if v is not None else None


async def price_for(deployment_env: str) -> Price | None:
    """Pricing row for a deployment env var name (e.g. AZURE_OPENAI_CHAT_DEPLOYMENT), cached for 60 s."""
    global _cache_at
    if time.monotonic() - _cache_at > _TTL:
        try:
            from app.db.session import get_sessionmaker

            async with get_sessionmaker()() as session:
                rows = (await session.scalars(select(ModelPricing))).all()
            _cache.clear()
            for r in rows:
                _cache[r.deployment_env] = Price(
                    _f(r.input_usd_per_1m), _f(r.cached_input_usd_per_1m), _f(r.output_usd_per_1m)
                )
            _cache_at = time.monotonic()
        except Exception:
            return None
    return _cache.get(deployment_env)


def invalidate_price_cache() -> None:
    global _cache_at
    _cache_at = 0.0

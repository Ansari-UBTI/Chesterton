"""Pricing service: load tenants/buildings/rules/GLM once and run the pure pricing engine over them."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Claim, Policy
from app.db.repo import load_buildings, load_glm, load_rules, load_tenants
from app.db.settings import get_today
from app.domain.dates import add_months
from app.domain.pricing import GlmTable, PriceResult, QuoteContext, price_quote
from app.domain.types import Building, RuleState, Tenant


@dataclass
class PricingBook:
    today: date
    rules: list[RuleState]
    tenants: dict[str, Tenant]
    buildings: dict[str, Building]
    glm: GlmTable
    claims_3y: dict[str, int]
    campus_accumulation: float

    def context(self, tenant: Tenant, *, renewal: bool = False, sum_insured: float | None = None) -> QuoteContext:
        return QuoteContext(
            start_date=self.today,
            sum_insured=float(sum_insured if sum_insured is not None else tenant.declared_sum_insured),
            claims_last_3y=self.claims_3y.get(tenant.id, 0),
            renewal=renewal,
            campus_accumulation=self.campus_accumulation,
        )

    def price(
        self,
        tenant: Tenant,
        *,
        rules: list[RuleState] | None = None,
        without: tuple[str, ...] = (),
        renewal: bool = False,
        sum_insured: float | None = None,
    ) -> PriceResult:
        return price_quote(
            tenant,
            self.buildings[tenant.building_id],
            rules if rules is not None else self.rules,
            self.glm,
            self.today,
            self.context(tenant, renewal=renewal, sum_insured=sum_insured),
            without=without,
        )


async def load_book(session: AsyncSession) -> PricingBook:
    today = await get_today(session)
    since = add_months(today, -36)
    claims = dict(
        (
            await session.execute(
                select(Claim.tenant_id, func.count())
                .where(Claim.loss_date > since, Claim.loss_date <= today)
                .group_by(Claim.tenant_id)
            )
        ).all()
    )
    accumulation = float(
        await session.scalar(select(func.coalesce(func.sum(Policy.sum_insured), 0)).where(Policy.status == "active"))
        or 0
    )
    return PricingBook(
        today=today,
        rules=await load_rules(session),
        tenants=await load_tenants(session),
        buildings=await load_buildings(session),
        glm=await load_glm(session),
        claims_3y={k: int(v) for k, v in claims.items()},
        campus_accumulation=accumulation,
    )


@dataclass(frozen=True)
class PortfolioImpact:
    premium_with: float
    premium_without: float
    tenants_affected: int

    @property
    def difference(self) -> float:
        return round(self.premium_with - self.premium_without, 2)


def rules_with(book: PricingBook, rule_id: str, change: Callable[[RuleState], RuleState | None]) -> list[RuleState]:
    """The rule book with `rule_id` changed (None = removed)."""
    out: list[RuleState] = []
    for r in book.rules:
        if r.id != rule_id:
            out.append(r)
        elif (new := change(r)) is not None:
            out.append(new)
    return out


def compare(book: PricingBook, a: list[RuleState], b: list[RuleState]) -> PortfolioImpact:
    """Campus-wide annual premium under rule book `a` vs rule book `b`, and how many tenants differ."""
    total_a = total_b = 0.0
    affected = 0
    for t in book.tenants.values():
        pa = book.price(t, rules=a).final_premium
        pb = book.price(t, rules=b).final_premium
        total_a += pa
        total_b += pb
        if abs(pa - pb) >= 0.5:
            affected += 1
    return PortfolioImpact(round(total_a, 2), round(total_b, 2), affected)


def portfolio_impact(
    book: PricingBook, rule_id: str, change: Callable[[RuleState], RuleState | None]
) -> PortfolioImpact:
    """Current rules vs `rule_id` changed (None = removed)."""
    return compare(book, book.rules, rules_with(book, rule_id, change))


def lighter_version(rule: RuleState, effect_value: float | None, scope: dict[str, object] | None) -> RuleState:
    return replace(
        rule,
        effect_value=effect_value if effect_value is not None else rule.effect_value,
        scope=dict(scope) if scope is not None else rule.scope,
    )

"""Read-only views for everyone: Quote Workbench, campus, knowledge graph. Prices come from the pricing engine."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import CurrentUser
from app.db.models import Claim, Policy, Quote
from app.db.session import get_session
from app.domain.lifecycle import is_enforced
from app.domain.pricing import scope_matches
from app.errors import NotFound
from app.services.graph import load_graph
from app.services.pricing import load_book
from app.services.rules_view import load_rule_context

router = APIRouter(prefix="/api", tags=["explore"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


# ---------------------------------------------------------------- Quote Workbench
class TenantOption(BaseModel):
    id: str
    company_name: str
    building_name: str
    occupancy_type: str
    sum_insured: int


@router.get("/quotes/tenants", response_model=list[TenantOption], summary="Tenants that can be priced")
async def quote_tenants(_: CurrentUser, session: SessionDep) -> list[TenantOption]:
    book = await load_book(session)
    return [
        TenantOption(
            id=t.id,
            company_name=t.company_name,
            building_name=book.buildings[t.building_id].name,
            occupancy_type=t.occupancy_type,
            sum_insured=t.declared_sum_insured,
        )
        for t in sorted(book.tenants.values(), key=lambda t: t.company_name)
    ]


class BuildingFacts(BaseModel):
    id: str
    name: str
    flood_zone: str
    year_built: int
    has_sprinklers: bool
    sprinkler_last_tested: date | None
    ev_chargers: int
    fire_noc_valid_till: date


class FactorOut(BaseModel):
    factor: str
    level: str
    relativity: float
    running_premium: float


class StepOut(BaseModel):
    rule_id: str
    label: str
    before: float
    after: float
    impact: float


class FlagOut(BaseModel):
    rule_id: str
    kind: str
    message: str
    blocking: bool


class PastQuoteOut(BaseModel):
    id: str
    quote_date: date
    outcome: str
    final_premium: float
    competitor_premium: float | None


class PriceOut(BaseModel):
    tenant: TenantOption
    floors: str
    building: BuildingFacts
    claims_last_3y: int
    base_premium: float
    factors: list[FactorOut]
    model_premium: float
    all_steps: list[StepOut] = Field(description="Every rule in force for this tenant, with nothing excluded")
    steps: list[StepOut] = Field(description="The waterfall with `without` excluded")
    final_premium: float
    price_with_all_rules: float
    without: list[str]
    flags: list[FlagOut]
    last_quote: PastQuoteOut | None


@router.get("/quotes/price", response_model=PriceOut, summary="Price a tenant, optionally without some rules (what-if)")
async def price(
    _: CurrentUser,
    session: SessionDep,
    tenant_id: str,
    without: Annotated[list[str], Query(max_length=20)] = [],  # noqa: B006
    renewal: bool = False,
) -> PriceOut:
    book = await load_book(session)
    tenant = book.tenants.get(tenant_id)
    if tenant is None:
        raise NotFound(f"Tenant {tenant_id} does not exist.")
    b = book.buildings[tenant.building_id]
    full = book.price(tenant, renewal=renewal)
    result = book.price(tenant, renewal=renewal, without=tuple(without)) if without else full
    last = (
        await session.scalars(
            select(Quote)
            .where(Quote.tenant_id == tenant.id, Quote.quote_date <= book.today)
            .order_by(Quote.quote_date.desc())
            .limit(1)
        )
    ).first()

    def steps(items: Any) -> list[StepOut]:
        return [
            StepOut(rule_id=s.rule_id, label=s.label, before=s.before, after=s.after, impact=s.impact) for s in items
        ]

    return PriceOut(
        tenant=TenantOption(
            id=tenant.id,
            company_name=tenant.company_name,
            building_name=b.name,
            occupancy_type=tenant.occupancy_type,
            sum_insured=tenant.declared_sum_insured,
        ),
        floors=f"{tenant.floor_from}–{tenant.floor_to}"
        if tenant.floor_from != tenant.floor_to
        else str(tenant.floor_from),
        building=BuildingFacts(
            id=b.id,
            name=b.name,
            flood_zone=b.flood_zone,
            year_built=b.year_built,
            has_sprinklers=b.has_sprinklers,
            sprinkler_last_tested=b.sprinkler_last_tested,
            ev_chargers=b.ev_chargers,
            fire_noc_valid_till=b.fire_noc_valid_till,
        ),
        claims_last_3y=book.claims_3y.get(tenant.id, 0),
        base_premium=result.model.base_premium,
        factors=[
            FactorOut(factor=f.factor, level=f.level, relativity=f.relativity, running_premium=f.running_premium)
            for f in result.model.steps
        ],
        model_premium=result.model.premium,
        all_steps=steps(full.steps),
        steps=steps(result.steps),
        final_premium=result.final_premium,
        price_with_all_rules=full.final_premium,
        without=list(without),
        flags=[FlagOut(rule_id=f.rule_id, kind=f.kind, message=f.message, blocking=f.blocking) for f in result.flags],
        last_quote=PastQuoteOut(
            id=last.id,
            quote_date=last.quote_date,
            outcome=last.outcome,
            final_premium=float(last.final_premium),
            competitor_premium=float(last.competitor_premium) if last.competitor_premium is not None else None,
        )
        if last
        else None,
    )


# ---------------------------------------------------------------- campus
class CampusTenant(BaseModel):
    id: str
    company_name: str
    occupancy_type: str
    floor_from: int
    floor_to: int
    sum_insured: int


class CampusRule(BaseModel):
    id: str
    title: str


class CampusBuilding(BaseModel):
    facts: BuildingFacts
    building_type: str
    floors: int
    sprinkler_test_overdue: bool
    noc_expiring: bool
    tenants: list[CampusTenant]
    active_policies: int
    insured_total: float
    claims: int
    claims_amount: float
    rules: list[CampusRule]


@router.get("/campus", response_model=list[CampusBuilding], summary="DLF Porur: buildings, tenants, risks and rules")
async def campus(_: CurrentUser, session: SessionDep) -> list[CampusBuilding]:
    book = await load_book(session)
    policies: dict[str, tuple[int, float]] = defaultdict(lambda: (0, 0.0))
    for tenant_id, n, total in (
        await session.execute(
            select(Policy.tenant_id, func.count(), func.sum(Policy.sum_insured))
            .where(Policy.status == "active")
            .group_by(Policy.tenant_id)
        )
    ).all():
        building = book.tenants[tenant_id].building_id
        a, s = policies[building]
        policies[building] = (a + int(n), s + float(total))
    claims = {
        bid: (int(n), float(total))
        for bid, n, total in (
            await session.execute(
                select(Claim.building_id, func.count(), func.sum(Claim.amount))
                .where(Claim.loss_date <= book.today)
                .group_by(Claim.building_id)
            )
        ).all()
    }
    enforced = [r for r in book.rules if is_enforced(r)]
    out = []
    for b in sorted(book.buildings.values(), key=lambda b: b.id):
        tenants = sorted((t for t in book.tenants.values() if t.building_id == b.id), key=lambda t: -t.floor_from)
        rules = [
            r
            for r in enforced
            if any(scope_matches(r.scope, t, b, book.context(t)) for t in tenants) and "model" not in r.scope
        ]
        tested = b.sprinkler_last_tested
        out.append(
            CampusBuilding(
                facts=BuildingFacts(
                    id=b.id,
                    name=b.name,
                    flood_zone=b.flood_zone,
                    year_built=b.year_built,
                    has_sprinklers=b.has_sprinklers,
                    sprinkler_last_tested=tested,
                    ev_chargers=b.ev_chargers,
                    fire_noc_valid_till=b.fire_noc_valid_till,
                ),
                building_type=b.building_type,
                floors=b.floors,
                sprinkler_test_overdue=b.has_sprinklers and (tested is None or (book.today - tested).days > 365),
                noc_expiring=(b.fire_noc_valid_till - book.today).days <= 30,
                tenants=[
                    CampusTenant(
                        id=t.id,
                        company_name=t.company_name,
                        occupancy_type=t.occupancy_type,
                        floor_from=t.floor_from,
                        floor_to=t.floor_to,
                        sum_insured=t.declared_sum_insured,
                    )
                    for t in tenants
                ],
                active_policies=policies[b.id][0],
                insured_total=policies[b.id][1],
                claims=claims.get(b.id, (0, 0.0))[0],
                claims_amount=claims.get(b.id, (0, 0.0))[1],
                rules=[CampusRule(id=r.id, title=r.title) for r in rules],
            )
        )
    return out


# ---------------------------------------------------------------- knowledge graph
class NodeOut(BaseModel):
    id: str
    type: str
    label: str
    sub: str
    status: str | None
    data: dict[str, Any]


class EdgeOut(BaseModel):
    id: str
    source: str
    target: str
    label: str
    kind: str


class GraphOut(BaseModel):
    nodes: list[NodeOut]
    edges: list[EdgeOut]


@router.get("/graph", response_model=GraphOut, summary="Knowledge graph, or one rule's Fence Map")
async def graph(_: CurrentUser, session: SessionDep, rule_id: str | None = None) -> GraphOut:
    g = await load_graph(session, await load_rule_context(session))
    if rule_id:
        root = f"rule:{rule_id.upper()}"
        if root not in g.nodes:
            raise NotFound(f"Rule {rule_id} does not exist.")
        g = g.neighbourhood(root)
    return GraphOut(
        nodes=[
            NodeOut(id=n.id, type=n.type, label=n.label, sub=n.sub, status=n.status, data=n.data)
            for n in g.nodes.values()
        ],
        edges=[
            EdgeOut(id=e.id, source=e.source, target=e.target, label=e.label, kind=e.kind) for e in g.edges.values()
        ],
    )

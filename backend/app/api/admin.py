"""Admin: usage & metrics, traces, users ↔ personas, model pricing. Every route requires an (effective) admin."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AdminUser, next_user_id
from app.db.models import AppSetting, AuthIdentity, LlmCall, ModelPricing, Span, Trace, User
from app.db.session import get_session
from app.db.settings import USD_INR_RATE, get_usd_inr_rate
from app.errors import Conflict, NotFound, UnprocessableRule
from app.obs.cost import invalidate_price_cache

router = APIRouter(prefix="/api/admin", tags=["admin"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


# ---------------------------------------------------------------- usage & metrics
class UsageTotals(BaseModel):
    calls: int
    errors: int
    input_tokens: int
    cached_tokens: int
    output_tokens: int
    reasoning_tokens: int
    cost_usd: float | None
    unpriced_calls: int
    p50_ms: float | None
    p95_ms: float | None
    ttft_ms: float | None


class UsageRow(UsageTotals):
    key: str


class RouteRow(BaseModel):
    route: str
    method: str
    calls: int
    errors: int
    p50_ms: float
    p95_ms: float


class SlowTrace(BaseModel):
    id: str
    name: str
    started_at: datetime
    duration_ms: int
    status: str


class UsageOut(BaseModel):
    days: int
    totals: UsageTotals
    by_feature: list[UsageRow]
    by_model: list[UsageRow]
    by_day: list[UsageRow]
    routes: list[RouteRow]
    slowest: list[SlowTrace]
    usd_inr_rate: float | None
    pricing_missing: bool


_AGG = """
  COUNT(*) AS calls,
  COUNT(*) FILTER (WHERE status = 'error') AS errors,
  COALESCE(SUM(input_tokens), 0) AS input_tokens,
  COALESCE(SUM(cached_tokens), 0) AS cached_tokens,
  COALESCE(SUM(output_tokens), 0) AS output_tokens,
  COALESCE(SUM(reasoning_tokens), 0) AS reasoning_tokens,
  SUM(cost_usd)::float AS cost_usd,
  COUNT(*) FILTER (WHERE cost_usd IS NULL) AS unpriced_calls,
  percentile_cont(0.5) WITHIN GROUP (ORDER BY latency_ms) AS p50_ms,
  percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95_ms,
  AVG(ttft_ms)::float AS ttft_ms
FROM llm_calls WHERE created_at > now() - make_interval(days => :days)
"""


@router.get("/usage", response_model=UsageOut, summary="Tokens, cost, latency and errors")
async def usage(_: AdminUser, session: SessionDep, days: Annotated[int, Query(ge=1, le=90)] = 30) -> UsageOut:
    p = {"days": days}

    async def grouped(expr: str, order: str) -> list[UsageRow]:
        # `expr` and `order` are constants from this module, never user input.
        sql = text(f"SELECT {expr} AS key, {_AGG} GROUP BY 1 ORDER BY {order}")
        return [UsageRow(**r) for r in (await session.execute(sql, p)).mappings()]

    totals = UsageTotals(**(await session.execute(text(f"SELECT {_AGG}"), p)).mappings().one())
    routes = await session.execute(
        text("""
        SELECT route, method, COUNT(*) AS calls, COUNT(*) FILTER (WHERE status_code >= 500) AS errors,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY duration_ms) AS p50_ms,
               percentile_cont(0.95) WITHIN GROUP (ORDER BY duration_ms) AS p95_ms
        FROM request_logs WHERE created_at > now() - make_interval(days => :days)
        GROUP BY route, method ORDER BY p95_ms DESC LIMIT 15"""),
        p,
    )
    slow = await session.execute(
        text("""
        SELECT id, name, started_at, duration_ms, status FROM traces
        WHERE duration_ms IS NOT NULL AND started_at > now() - make_interval(days => :days)
        ORDER BY duration_ms DESC LIMIT 10"""),
        p,
    )
    pricing = (await session.scalars(select(ModelPricing))).all()
    return UsageOut(
        days=days,
        totals=totals,
        by_feature=await grouped("feature", "calls DESC"),
        by_model=await grouped("model", "calls DESC"),
        by_day=await grouped("to_char(created_at AT TIME ZONE 'Asia/Kolkata', 'YYYY-MM-DD')", "1"),
        routes=[RouteRow(**r) for r in routes.mappings()],
        slowest=[SlowTrace(**r) for r in slow.mappings()],
        usd_inr_rate=await get_usd_inr_rate(session),
        pricing_missing=any(m.input_usd_per_1m is None for m in pricing),
    )


# ---------------------------------------------------------------- trace waterfall
class SpanOut(BaseModel):
    id: str
    parent_id: str | None
    name: str
    kind: str
    offset_ms: int
    duration_ms: int
    status: str
    attributes: dict[str, Any]


class TraceCall(BaseModel):
    feature: str
    model: str
    input_tokens: int
    cached_tokens: int
    output_tokens: int
    reasoning_tokens: int
    cost_usd: float | None
    latency_ms: int
    ttft_ms: int | None
    status: str


class TraceOut(BaseModel):
    id: str
    name: str
    started_at: datetime
    duration_ms: int
    status: str
    error: str | None
    user_name: str | None
    spans: list[SpanOut]
    calls: list[TraceCall]


@router.get("/traces/{trace_id}", response_model=TraceOut, summary="Span waterfall for one trace")
async def trace_detail(trace_id: str, _: AdminUser, session: SessionDep) -> TraceOut:
    trace = await session.get(Trace, trace_id)
    if trace is None:
        raise NotFound("That trace does not exist.")
    user = await session.get(User, trace.user_id) if trace.user_id else None
    spans = (await session.scalars(select(Span).where(Span.trace_id == trace_id).order_by(Span.started_at))).all()
    calls = (
        await session.scalars(select(LlmCall).where(LlmCall.trace_id == trace_id).order_by(LlmCall.created_at))
    ).all()
    return TraceOut(
        id=trace.id,
        name=trace.name,
        started_at=trace.started_at,
        duration_ms=trace.duration_ms or 0,
        status=trace.status,
        error=trace.error,
        user_name=user.name if user else None,
        spans=[
            SpanOut(
                id=s.id,
                parent_id=s.parent_id,
                name=s.name,
                kind=s.kind,
                offset_ms=max(0, int((s.started_at - trace.started_at).total_seconds() * 1000)),
                duration_ms=s.duration_ms or 0,
                status=s.status,
                attributes=s.attributes or {},
            )
            for s in spans
        ],
        calls=[
            TraceCall(
                feature=c.feature,
                model=c.model,
                input_tokens=c.input_tokens,
                cached_tokens=c.cached_tokens,
                output_tokens=c.output_tokens,
                reasoning_tokens=c.reasoning_tokens,
                cost_usd=float(c.cost_usd) if c.cost_usd is not None else None,
                latency_ms=c.latency_ms,
                ttft_ms=c.ttft_ms,
                status=c.status,
            )
            for c in calls
        ],
    )


# ---------------------------------------------------------------- users & roles
class IdentityOut(BaseModel):
    email: str
    display_name: str | None
    user_id: str
    last_login_at: datetime | None


class PersonaOut(BaseModel):
    id: str
    name: str
    title: str
    role: str
    persona: str
    is_seed: bool


class UsersOut(BaseModel):
    identities: list[IdentityOut]
    personas: list[PersonaOut]


EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
AppRole = Literal["staff", "owner", "admin"]
JobPersona = Literal[
    "underwriter",
    "pricing_analyst",
    "risk_surveyor",
    "pricing_actuary",
    "head_of_underwriting",
    "chief_actuary",
    "platform_admin",
]


class IdentityIn(BaseModel):
    email: str = Field(pattern=EMAIL_PATTERN, max_length=254)
    user_id: str


class PersonIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(pattern=EMAIL_PATTERN, max_length=254)
    title: str = Field(min_length=2, max_length=120)
    persona: JobPersona
    role: AppRole


async def _users(session: AsyncSession) -> UsersOut:
    identities = (await session.scalars(select(AuthIdentity).order_by(AuthIdentity.email))).all()
    people = (await session.scalars(select(User).where(User.status == "active").order_by(User.is_seed, User.id))).all()
    return UsersOut(
        identities=[
            IdentityOut(email=i.email, display_name=i.display_name, user_id=i.user_id, last_login_at=i.last_login_at)
            for i in identities
        ],
        personas=[
            PersonaOut(id=u.id, name=u.name, title=u.title, role=u.role, persona=u.persona, is_seed=u.is_seed)
            for u in people
        ],
    )


@router.get("/users", response_model=UsersOut, summary="Sign-in emails and the person they act as")
async def users(_: AdminUser, session: SessionDep) -> UsersOut:
    return await _users(session)


@router.put("/users", response_model=UsersOut, summary="Map a sign-in email to a person (adds it if new)")
async def map_user(body: IdentityIn, ctx: AdminUser, session: SessionDep) -> UsersOut:
    email = body.email.strip().lower()
    async with session.begin():
        person = await session.get(User, body.user_id)
        if person is None or person.status != "active":
            raise UnprocessableRule("Choose an active person.")
        if email == ctx.identity.email and person.role != "admin":
            raise UnprocessableRule("You can't remove your own admin access. Use View as to see another role.")
        row = await session.get(AuthIdentity, email)
        if row is None:
            session.add(AuthIdentity(email=email, user_id=person.id))
        else:
            row.user_id = person.id
    return await _users(session)


@router.post("/people", response_model=UsersOut, summary="Create a real person with a role and link their email")
async def create_person(body: PersonIn, ctx: AdminUser, session: SessionDep) -> UsersOut:
    email = body.email.strip().lower()
    if email == ctx.identity.email and body.role != "admin":
        raise UnprocessableRule("You can't remove your own admin access. Give yourself the admin role.")
    async with session.begin():
        taken = await session.scalar(select(User.id).where(func.lower(User.email) == email))
        if taken is not None:
            raise Conflict(f"{email} already belongs to person {taken}. Pick them under Sign-in accounts instead.")
        user_id = await next_user_id(session)
        session.add(
            User(
                id=user_id,
                name=body.name.strip(),
                email=email,
                persona=body.persona,
                role=body.role,
                title=body.title.strip(),
                status="active",
                is_seed=False,
            )
        )
        await session.flush()
        row = await session.get(AuthIdentity, email)
        if row is None:
            session.add(AuthIdentity(email=email, user_id=user_id, display_name=body.name.strip()))
        else:
            row.user_id = user_id
    return await _users(session)


# ---------------------------------------------------------------- settings
Price = Annotated[float | None, Field(ge=0, le=10_000)]


class ModelPriceOut(BaseModel):
    model: str
    kind: str
    input_usd_per_1m: float | None
    cached_input_usd_per_1m: float | None
    output_usd_per_1m: float | None


class SettingsOut(BaseModel):
    usd_inr_rate: float | None
    models: list[ModelPriceOut]


class ModelPriceIn(BaseModel):
    model: str
    input_usd_per_1m: Price = None
    cached_input_usd_per_1m: Price = None
    output_usd_per_1m: Price = None


class SettingsIn(BaseModel):
    usd_inr_rate: float | None = Field(default=None, gt=0, le=1000)
    models: list[ModelPriceIn] = Field(max_length=20)


def _num(v: Decimal | None) -> float | None:
    return float(v) if v is not None else None


async def _settings(session: AsyncSession) -> SettingsOut:
    rows = (await session.scalars(select(ModelPricing).order_by(ModelPricing.kind, ModelPricing.model))).all()
    return SettingsOut(
        usd_inr_rate=await get_usd_inr_rate(session),
        models=[
            ModelPriceOut(
                model=m.model,
                kind=m.kind,
                input_usd_per_1m=_num(m.input_usd_per_1m),
                cached_input_usd_per_1m=_num(m.cached_input_usd_per_1m),
                output_usd_per_1m=_num(m.output_usd_per_1m),
            )
            for m in rows
        ],
    )


@router.get("/settings", response_model=SettingsOut, summary="Model pricing and USD→INR rate")
async def read_settings(_: AdminUser, session: SessionDep) -> SettingsOut:
    return await _settings(session)


@router.put("/settings", response_model=SettingsOut, summary="Save model pricing and USD→INR rate")
async def save_settings(body: SettingsIn, _: AdminUser, session: SessionDep) -> SettingsOut:
    async with session.begin():
        for m in body.models:
            row = await session.get(ModelPricing, m.model)
            if row is None:
                raise NotFound(f"Model {m.model} is not in the pricing table.")
            # Embedding models have no output tokens: store 0 so their cost can be computed.
            output = 0.0 if row.kind == "embedding" and m.input_usd_per_1m is not None else m.output_usd_per_1m
            for column, value in (
                ("input_usd_per_1m", m.input_usd_per_1m),
                ("cached_input_usd_per_1m", m.cached_input_usd_per_1m),
                ("output_usd_per_1m", output),
            ):
                setattr(row, column, Decimal(str(value)) if value is not None else None)
        rate = await session.get(AppSetting, USD_INR_RATE)
        value_text = "" if body.usd_inr_rate is None else str(body.usd_inr_rate)
        if rate is None:
            session.add(AppSetting(key=USD_INR_RATE, value=value_text))
        else:
            rate.value = value_text
    invalidate_price_cache()
    return await _settings(session)

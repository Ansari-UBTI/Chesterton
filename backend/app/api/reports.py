"""Staff cost reports: what a rule cost (hours, lost deals)."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import CurrentUser
from app.db.models import CostReport, Quote, Rule, Tenant
from app.db.repo import new_id
from app.db.session import get_session
from app.db.settings import get_today
from app.errors import NotFound, UnprocessableRule

router = APIRouter(prefix="/api", tags=["cost reports"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


class CostReportIn(BaseModel):
    rule_id: str = Field(min_length=2, max_length=20)
    hours_lost: float = Field(ge=0, le=500)
    deal_value_lost: float = Field(default=0, ge=0, le=1e11)
    quote_id: str | None = Field(default=None, max_length=20)
    note: str | None = Field(default=None, max_length=1000)
    source: Literal["form", "ai_parsed"] = "form"


class CostReportOut(BaseModel):
    id: str
    rule_id: str
    rule_title: str
    report_date: date
    hours_lost: float
    deal_value_lost: float
    quote_id: str | None
    note: str | None
    source: Literal["form", "ai_parsed"]


class QuoteOption(BaseModel):
    id: str
    tenant_id: str
    tenant_name: str
    quote_date: date
    outcome: Literal["won", "lost", "pending"]
    final_premium: float
    competitor_premium: float | None


class RuleOption(BaseModel):
    id: str
    title: str


class ReportOptionsOut(BaseModel):
    rules: list[RuleOption]
    quotes: list[QuoteOption]


@router.get("/cost-reports/options", response_model=ReportOptionsOut, summary="Rules and my recent quotes for the form")
async def report_options(ctx: CurrentUser, session: SessionDep) -> ReportOptionsOut:
    rules = (
        await session.scalars(select(Rule).where(Rule.status.in_(("active", "escalated"))).order_by(Rule.id))
    ).all()
    rows = (
        await session.execute(
            select(Quote, Tenant.company_name)
            .join(Tenant, Tenant.id == Quote.tenant_id)
            .where(Quote.underwriter_id == ctx.user.id)
            .order_by(Quote.quote_date.desc())
            .limit(40)
        )
    ).all()
    if not rows:  # owners/admins rarely quote: offer the latest quotes overall
        rows = (
            await session.execute(
                select(Quote, Tenant.company_name)
                .join(Tenant, Tenant.id == Quote.tenant_id)
                .order_by(Quote.quote_date.desc())
                .limit(40)
            )
        ).all()
    return ReportOptionsOut(
        rules=[RuleOption(id=r.id, title=r.title) for r in rules],
        quotes=[
            QuoteOption(
                id=q.id,
                tenant_id=q.tenant_id,
                tenant_name=name,
                quote_date=q.quote_date,
                outcome=q.outcome,
                final_premium=float(q.final_premium),
                competitor_premium=float(q.competitor_premium) if q.competitor_premium is not None else None,
            )
            for q, name in rows
        ],
    )


def _out(c: CostReport, title: str) -> CostReportOut:
    return CostReportOut(
        id=c.id,
        rule_id=c.rule_id,
        rule_title=title,
        report_date=c.report_date,
        hours_lost=float(c.hours_lost),
        deal_value_lost=float(c.deal_value_lost),
        quote_id=c.quote_id,
        note=c.note,
        source=c.source,
    )


@router.post("/cost-reports", response_model=CostReportOut, status_code=201, summary="Report what a rule cost you")
async def create_cost_report(body: CostReportIn, ctx: CurrentUser, session: SessionDep) -> CostReportOut:
    async with session.begin():
        rule = await session.get(Rule, body.rule_id.upper())
        if rule is None:
            raise NotFound(f"Rule {body.rule_id} does not exist.")
        if rule.status not in {"active", "escalated"}:
            raise UnprocessableRule(f"{rule.id} is {rule.status} and no longer applies, so it can't cost you time.")
        if body.hours_lost == 0 and body.deal_value_lost == 0:
            raise UnprocessableRule("Report some hours lost or a deal value lost.")
        if body.quote_id and await session.get(Quote, body.quote_id) is None:
            raise UnprocessableRule(f"Quote {body.quote_id} does not exist.")
        row = CostReport(
            id=new_id("C"),
            rule_id=rule.id,
            reported_by=ctx.user.id,
            report_date=await get_today(session),
            hours_lost=body.hours_lost,
            deal_value_lost=body.deal_value_lost,
            quote_id=body.quote_id,
            note=(body.note or "").strip() or None,
            source=body.source,
            is_seed=False,
        )
        session.add(row)
        title = rule.title
    return _out(row, title)


@router.get("/cost-reports/mine", response_model=list[CostReportOut], summary="My cost reports")
async def my_cost_reports(ctx: CurrentUser, session: SessionDep) -> list[CostReportOut]:
    rows = (
        await session.execute(
            select(CostReport, Rule.title)
            .join(Rule, Rule.id == CostReport.rule_id)
            .where(CostReport.reported_by == ctx.user.id)
            .order_by(CostReport.report_date.desc(), CostReport.id.desc())
            .limit(100)
        )
    ).all()
    return [_out(c, t) for c, t in rows]

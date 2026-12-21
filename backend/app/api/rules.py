"""Rules register, rule detail and owner decisions."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, CurrentUser
from app.db.models import CostReport, Document, Rule, RuleHistory, RuleReview, User
from app.db.repo import (
    add_notifications,
    apply_rule_state,
    history_row,
    load_buildings,
    load_glm,
    load_tenants,
    new_id,
    to_person,
    to_rule_state,
)
from app.db.session import get_session
from app.db.settings import get_today
from app.domain.double_charge import detect_double_charge
from app.domain.lifecycle import (
    Decision,
    LifecycleError,
    LighterChange,
    NotAllowedError,
    decide,
    reassign,
    request_revival,
    revive,
)
from app.domain.types import Person
from app.errors import Forbidden, NotFound, UnprocessableRule
from app.services.rules_view import (
    RuleContext,
    best_matching_sentence,
    load_rule_context,
    permissions,
    person_ref,
    rule_savings,
    summary,
)

router = APIRouter(prefix="/api", tags=["rules"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]

Tier = Literal["critical", "standard", "light"]
StoredStatus = Literal["active", "lapsed", "escalated", "retired"]
DisplayStatusName = Literal[
    "active", "expiring", "overdue", "lapsed", "renewed", "escalated", "orphaned", "restored", "retired"
]
Verdict = Literal["strong_case_to_keep", "review", "weak_case_to_keep"]
AiGrade = Literal["strong", "weak", "missing_evidence"]


class PersonRef(BaseModel):
    id: str
    name: str
    title: str
    status: Literal["active", "left"]
    role: Literal["staff", "owner", "admin"]


class RuleSummaryOut(BaseModel):
    id: str
    title: str
    description: str
    rule_type: str
    tier: Tier
    effect_type: str
    effect_value: float | None
    effect_label: str
    scope: dict[str, Any]
    status: StoredStatus
    display_status: DisplayStatusName
    days_left: int
    expiry_date: date
    lapsed_on: date | None
    last_renewed_on: date | None
    created_on: date
    review_period_months: int
    owner: PersonRef
    accountable: PersonRef = Field(description="Owner, or the Chief Actuary when the owner has left.")
    is_orphan: bool
    is_enforced: bool
    is_expiring: bool = Field(description="Active and 14 days or less from expiry.")
    double_charge: bool
    overlaps_glm_factor: str | None
    hours_lost_12m: float
    lost_quotes_12m: int
    verdict: Verdict
    source_document_id: str | None


class ScorecardOut(BaseModel):
    window_start: date
    hours_lost: float
    deal_value_lost: float
    premium_added: float
    lost_quotes_with_rule: int
    quotes_affected: int
    related_claims_since_created: int
    related_claims_amount: float
    model_already_prices: str | None
    verdict: Verdict
    verdict_reasons: list[str]


class DoubleChargeRowOut(BaseModel):
    building_id: str
    building_name: str
    level: str
    model_relativity: float
    rule_factor: float
    combined_load: float
    tenants_affected: int


class DoubleChargeOut(BaseModel):
    factor: str
    rows: list[DoubleChargeRowOut]
    worst_case: str


class SourceDocOut(BaseModel):
    id: str
    title: str
    doc_type: str
    doc_date: date | None
    author_name: str | None
    body: str
    highlight: str | None


class ReviewOut(BaseModel):
    id: str
    reviewer: PersonRef
    submitted_on: date
    justification: str
    ai_grade: AiGrade | None
    ai_feedback: str | None
    decision: Literal["pending", "renew", "lighten", "let_lapse"]
    new_expiry: date | None
    lighter_proposal: str | None


class PermissionsOut(BaseModel):
    can_decide: bool
    can_reassign: bool
    can_revive: bool
    can_request_revival: bool
    can_report_cost: bool
    max_months: int


class RuleSavingsOut(BaseModel):
    hours_saved: float
    overcharge_removed: float


class RuleDetailOut(RuleSummaryOut):
    original_reason: str
    scorecard: ScorecardOut
    double_charge_detail: DoubleChargeOut | None
    source: SourceDocOut | None
    latest_review: ReviewOut | None
    permissions: PermissionsOut
    savings: RuleSavingsOut | None
    owner_candidates: list[PersonRef]


class HistoryEventOut(BaseModel):
    id: str
    event: str
    actor: PersonRef | None = Field(description="null = system")
    event_date: date
    details: str | None


class RuleCostReportOut(BaseModel):
    id: str
    reporter: PersonRef
    report_date: date
    hours_lost: float
    deal_value_lost: float
    quote_id: str | None
    note: str | None
    source: Literal["form", "ai_parsed"]


class LighterIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    effect_value: float | None = Field(default=None, ge=0)
    scope: dict[str, Any] | None = None


class DecisionIn(BaseModel):
    kind: Literal["justify", "renew", "lighten", "let_lapse"]
    justification: str = Field(default="", max_length=4000)
    months: int | None = Field(default=None, ge=1, le=24)
    lighter: LighterIn | None = None
    ai_grade: AiGrade | None = Field(default=None, description="Advisory AI grade shown to the owner (never blocks).")
    ai_feedback: str | None = Field(default=None, max_length=4000)


class ReviveIn(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)
    months: int = Field(ge=1, le=24)


class RevivalRequestIn(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)


class ReassignIn(BaseModel):
    owner_id: str


class PersonOut(PersonRef):
    persona: str


# ---------------------------------------------------------------- helpers
def _actor(ctx: AuthContext) -> Person:
    return to_person(ctx.user)


def _via(_: AuthContext) -> str | None:
    return None


def _rule_or_404(rc: RuleContext, rule_id: str) -> Any:
    rule = rc.rule(rule_id.upper())
    if rule is None:
        raise NotFound(f"Rule {rule_id} does not exist.")
    return rule


async def _detail(session: AsyncSession, rc: RuleContext, rule_id: str, actor: Person) -> RuleDetailOut:
    rule = _rule_or_404(rc, rule_id)
    data = summary(rc, rule)
    card = rc.scorecard(rule)
    dc = detect_double_charge(
        rule,
        (await load_buildings(session)).values(),
        (await load_tenants(session)).values(),
        await load_glm(session),
        rc.today,
    )
    source: SourceDocOut | None = None
    row = rc.rows[rule.id]
    if row.source_document_id:
        doc = await session.get(Document, row.source_document_id)
        if doc is not None:
            author = rc.people.get(doc.author_id or "")
            source = SourceDocOut(
                id=doc.id,
                title=doc.title,
                doc_type=doc.doc_type,
                doc_date=doc.doc_date,
                author_name=author.name if author else None,
                body=doc.body,
                highlight=best_matching_sentence(doc.body, row.original_reason),
            )
    review_row = await session.scalar(
        select(RuleReview)
        .where(RuleReview.rule_id == rule.id)
        .order_by(RuleReview.submitted_on.desc(), RuleReview.id.desc())
    )
    latest_review = (
        ReviewOut(
            id=review_row.id,
            reviewer=PersonRef(**person_ref(rc.people.get(review_row.reviewer_id), review_row.reviewer_id)),
            submitted_on=review_row.submitted_on,
            justification=review_row.justification,
            ai_grade=review_row.ai_grade,
            ai_feedback=review_row.ai_feedback,
            decision=review_row.decision,
            new_expiry=review_row.new_expiry,
            lighter_proposal=review_row.lighter_proposal,
        )
        if review_row
        else None
    )
    # Only real people can be given a rule; the demo people stay as history.
    candidates = [
        PersonRef(**person_ref(p))
        for p in rc.people.values()
        if p.role in {"owner", "admin"} and not p.has_left and not p.is_seed
    ]
    savings = rule_savings(rc, rule)
    return RuleDetailOut(
        **data,
        original_reason=row.original_reason,
        scorecard=ScorecardOut(
            window_start=card.window_start,
            hours_lost=card.hours_lost,
            deal_value_lost=card.deal_value_lost,
            premium_added=card.premium_added,
            lost_quotes_with_rule=card.lost_quotes_with_rule,
            quotes_affected=card.quotes_affected,
            related_claims_since_created=card.related_claims_since_created,
            related_claims_amount=card.related_claims_amount,
            model_already_prices=card.model_already_prices,
            verdict=card.verdict,
            verdict_reasons=list(card.verdict_reasons),
        ),
        double_charge_detail=(
            DoubleChargeOut(
                factor=dc.factor,
                rows=[DoubleChargeRowOut(**row_.__dict__) for row_ in dc.rows],
                worst_case=dc.worst_case,
            )
            if dc
            else None
        ),
        source=source,
        latest_review=latest_review,
        permissions=PermissionsOut(**permissions(rc, rule, actor)),
        savings=RuleSavingsOut(**savings) if savings else None,
        owner_candidates=sorted(candidates, key=lambda p: p.name),
    )


def _business_error(exc: LifecycleError) -> Exception:
    return Forbidden(str(exc)) if isinstance(exc, NotAllowedError) else UnprocessableRule(str(exc))


# ---------------------------------------------------------------- reads
@router.get("/rules", response_model=list[RuleSummaryOut], summary="Rules register")
async def list_rules(_: CurrentUser, session: SessionDep) -> list[RuleSummaryOut]:
    rc = await load_rule_context(session)
    return [RuleSummaryOut(**summary(rc, r)) for r in rc.rules]


@router.get("/people", response_model=list[PersonOut], summary="People (for owner pickers and names)")
async def list_people(_: CurrentUser, session: SessionDep) -> list[PersonOut]:
    users = (await session.scalars(select(User).order_by(User.id))).all()
    return [PersonOut(**person_ref(to_person(u)), persona=u.persona) for u in users]


@router.get("/rules/{rule_id}", response_model=RuleDetailOut, summary="Rule detail with scorecard")
async def get_rule(rule_id: str, ctx: CurrentUser, session: SessionDep) -> RuleDetailOut:
    rc = await load_rule_context(session)
    return await _detail(session, rc, rule_id, _actor(ctx))


@router.get("/rules/{rule_id}/history", response_model=list[HistoryEventOut], summary="Rule timeline")
async def rule_history(rule_id: str, _: CurrentUser, session: SessionDep) -> list[HistoryEventOut]:
    rc = await load_rule_context(session)
    rule = _rule_or_404(rc, rule_id)
    rows = (
        await session.scalars(
            select(RuleHistory)
            .where(RuleHistory.rule_id == rule.id)
            .order_by(RuleHistory.event_date.desc(), RuleHistory.id.desc())
        )
    ).all()
    return [
        HistoryEventOut(
            id=h.id,
            event=h.event,
            actor=None if h.actor_id == "system" else PersonRef(**person_ref(rc.people.get(h.actor_id), h.actor_id)),
            event_date=h.event_date,
            details=h.details,
        )
        for h in rows
    ]


@router.get("/rules/{rule_id}/cost-reports", response_model=list[RuleCostReportOut], summary="Cost reports for a rule")
async def rule_cost_reports(rule_id: str, _: CurrentUser, session: SessionDep) -> list[RuleCostReportOut]:
    rc = await load_rule_context(session)
    rule = _rule_or_404(rc, rule_id)
    rows = (
        await session.scalars(
            select(CostReport)
            .where(CostReport.rule_id == rule.id)
            .order_by(CostReport.report_date.desc(), CostReport.id.desc())
        )
    ).all()
    return [
        RuleCostReportOut(
            id=c.id,
            reporter=PersonRef(**person_ref(rc.people.get(c.reported_by), c.reported_by)),
            report_date=c.report_date,
            hours_lost=float(c.hours_lost),
            deal_value_lost=float(c.deal_value_lost),
            quote_id=c.quote_id,
            note=c.note,
            source=c.source,
        )
        for c in rows
    ]


# ---------------------------------------------------------------- decisions
async def _locked_rule(session: AsyncSession, rule_id: str) -> Rule:
    row = await session.scalar(select(Rule).where(Rule.id == rule_id.upper()).with_for_update())
    if row is None:
        raise NotFound(f"Rule {rule_id} does not exist.")
    return row


@router.post(
    "/rules/{rule_id}/decision",
    response_model=RuleDetailOut,
    summary="Owner decision: justify, renew, lighten, let lapse",
)
async def post_decision(rule_id: str, body: DecisionIn, ctx: CurrentUser, session: SessionDep) -> RuleDetailOut:
    actor = _actor(ctx)
    async with session.begin():
        today = await get_today(session)
        row = await _locked_rule(session, rule_id)
        owner_row = await session.get(User, row.owner_user_id)
        lighter = (
            LighterChange(
                effect_value=body.lighter.effect_value,
                scope=body.lighter.scope,
                description=body.lighter.description,
                title=body.lighter.title,
            )
            if body.lighter
            else None
        )
        try:
            out = decide(
                to_rule_state(row),
                to_person(owner_row) if owner_row else None,
                actor,
                Decision(body.kind, body.justification, body.months, lighter),
                today,
            )
        except LifecycleError as exc:
            raise _business_error(exc) from exc
        apply_rule_state(row, out.rule)
        grade_note = f" AI grade: {body.ai_grade}." if body.ai_grade else ""
        event = replace(out.event, details=out.event.details + grade_note)
        session.add(history_row(event, via=_via(ctx)))
        pending = await session.scalar(
            select(RuleReview).where(
                RuleReview.rule_id == row.id, RuleReview.decision == "pending", RuleReview.reviewer_id == actor.id
            )
        )
        if pending is not None and out.review_decision != "pending":
            pending.decision = out.review_decision
            pending.new_expiry = out.new_expiry
            pending.justification = out.justification
            if body.ai_grade:
                pending.ai_grade, pending.ai_feedback = body.ai_grade, body.ai_feedback
        else:
            session.add(
                RuleReview(
                    id=new_id("RV"),
                    rule_id=row.id,
                    reviewer_id=actor.id,
                    submitted_on=today,
                    justification=out.justification,
                    ai_grade=body.ai_grade,
                    ai_feedback=body.ai_feedback,
                    decision=out.review_decision,
                    new_expiry=out.new_expiry,
                    lighter_proposal=(body.lighter.description if body.lighter else None),
                    is_seed=False,
                )
            )
        await add_notifications(session, out.notifications)
    rc = await load_rule_context(session)
    return await _detail(session, rc, rule_id, actor)


@router.post("/rules/{rule_id}/revive", response_model=RuleDetailOut, summary="Restore a lapsed rule with a reason")
async def post_revive(rule_id: str, body: ReviveIn, ctx: CurrentUser, session: SessionDep) -> RuleDetailOut:
    actor = _actor(ctx)
    async with session.begin():
        today = await get_today(session)
        row = await _locked_rule(session, rule_id)
        owner_row = await session.get(User, row.owner_user_id)
        try:
            out = revive(
                to_rule_state(row), to_person(owner_row) if owner_row else None, actor, body.reason, body.months, today
            )
        except LifecycleError as exc:
            raise _business_error(exc) from exc
        apply_rule_state(row, out.rule)
        session.add(history_row(out.event, via=_via(ctx)))
    rc = await load_rule_context(session)
    return await _detail(session, rc, rule_id, actor)


@router.post(
    "/rules/{rule_id}/revival-request", response_model=HistoryEventOut, summary="Ask the owner to restore a lapsed rule"
)
async def post_revival_request(
    rule_id: str, body: RevivalRequestIn, ctx: CurrentUser, session: SessionDep
) -> HistoryEventOut:
    actor = _actor(ctx)
    async with session.begin():
        today = await get_today(session)
        row = await _locked_rule(session, rule_id)
        owner_row = await session.get(User, row.owner_user_id)
        try:
            event, note = request_revival(
                to_rule_state(row), to_person(owner_row) if owner_row else None, actor, body.reason, today
            )
        except LifecycleError as exc:
            raise _business_error(exc) from exc
        h = history_row(event, via=_via(ctx))
        session.add(h)
        await add_notifications(session, [note])
    return HistoryEventOut(
        id=h.id, event=h.event, actor=PersonRef(**person_ref(actor)), event_date=h.event_date, details=h.details
    )


@router.post(
    "/rules/{rule_id}/reassign", response_model=RuleDetailOut, summary="Chief Actuary/admin: hand a rule to a new owner"
)
async def post_reassign(rule_id: str, body: ReassignIn, ctx: CurrentUser, session: SessionDep) -> RuleDetailOut:
    actor = _actor(ctx)
    async with session.begin():
        today = await get_today(session)
        row = await _locked_rule(session, rule_id)
        owner_row = await session.get(User, row.owner_user_id)
        new_owner = await session.get(User, body.owner_id)
        if new_owner is None:
            raise UnprocessableRule(f"User {body.owner_id} does not exist.")
        try:
            updated, event, note = reassign(
                to_rule_state(row), to_person(owner_row) if owner_row else None, actor, to_person(new_owner), today
            )
        except LifecycleError as exc:
            raise _business_error(exc) from exc
        apply_rule_state(row, updated)
        row.owner_role = new_owner.persona
        session.add(history_row(event, via=_via(ctx)))
        await add_notifications(session, [note])
    rc = await load_rule_context(session)
    return await _detail(session, rc, rule_id, actor)

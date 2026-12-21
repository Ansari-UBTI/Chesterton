"""Load rows and convert them to pure domain types (and back). No business rules here."""

from __future__ import annotations

import secrets
import time
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import replace
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Building as BuildingRow,
)
from app.db.models import (
    Claim,
    CostReport,
    GlmFactor,
    Notification,
    Quote,
    QuoteRule,
    Rule,
    RuleHistory,
    User,
)
from app.db.models import (
    Tenant as TenantRow,
)
from app.domain.notifications import LEGACY_REMINDER_KINDS, orphaned_key, reminder_key
from app.domain.pricing import GlmTable
from app.domain.types import (
    CHIEF_ACTUARY_ID,
    Building,
    ClaimFact,
    CostReportFact,
    HistoryEvent,
    NotificationDraft,
    Person,
    QuoteImpact,
    RuleState,
    Tenant,
)

LIFECYCLE_EVENTS = ("renewed", "lightened", "revived", "lapsed", "escalated", "reassigned")


def new_id(prefix: str) -> str:
    """Time-ordered id (orders same-day history/notifications). Wall clock is used for ordering only."""
    return f"{prefix}-{time.time_ns() // 1_000_000:012x}{secrets.token_hex(3)}"


# ---------------------------------------------------------------- converters
def to_person(u: User) -> Person:
    return Person(
        id=u.id,
        name=u.name,
        role=u.role,
        persona=u.persona,
        status=u.status,
        title=u.title,
        left_on=u.left_on,
        is_seed=u.is_seed,
    )


def to_rule_state(r: Rule) -> RuleState:
    return RuleState(
        id=r.id,
        title=r.title,
        tier=r.tier,
        rule_type=r.rule_type,
        effect_type=r.effect_type,
        effect_value=float(r.effect_value) if r.effect_value is not None else None,
        scope=dict(r.scope or {}),
        owner_user_id=r.owner_user_id,
        expiry_date=r.expiry_date,
        review_period_months=r.review_period_months,
        status=r.status,
        created_on=r.created_on,
        overlaps_glm_factor=r.overlaps_glm_factor,
        last_renewed_on=r.last_renewed_on,
        lapsed_on=r.lapsed_on,
        description=r.description,
        original_reason=r.original_reason,
    )


def apply_rule_state(row: Rule, state: RuleState) -> None:
    """Write the mutable lifecycle fields of a domain rule back to its row."""
    from decimal import Decimal

    row.title = state.title
    row.description = state.description
    row.status = state.status
    row.expiry_date = state.expiry_date
    row.last_renewed_on = state.last_renewed_on
    row.lapsed_on = state.lapsed_on
    row.owner_user_id = state.owner_user_id
    row.scope = state.scope
    row.effect_value = Decimal(str(state.effect_value)) if state.effect_value is not None else None


def to_building(b: BuildingRow) -> Building:
    return Building(
        id=b.id,
        name=b.name,
        building_type=b.building_type,
        floors=b.floors,
        year_built=b.year_built,
        flood_zone=b.flood_zone,
        has_sprinklers=b.has_sprinklers,
        ev_chargers=b.ev_chargers,
        fire_noc_valid_till=b.fire_noc_valid_till,
        sprinkler_last_tested=b.sprinkler_last_tested,
    )


def to_tenant(t: TenantRow) -> Tenant:
    return Tenant(
        id=t.id,
        company_name=t.company_name,
        building_id=t.building_id,
        occupancy_type=t.occupancy_type,
        declared_sum_insured=t.declared_sum_insured,
        has_server_room=t.has_server_room,
        has_gas_suppression=t.has_gas_suppression,
        uses_lpg=t.uses_lpg,
        floor_from=t.floor_from,
        floor_to=t.floor_to,
    )


# ---------------------------------------------------------------- loaders
async def load_people(session: AsyncSession) -> dict[str, Person]:
    return {u.id: to_person(u) for u in (await session.scalars(select(User))).all()}


async def load_users(session: AsyncSession) -> dict[str, User]:
    return {u.id: u for u in (await session.scalars(select(User))).all()}


async def load_rule_rows(session: AsyncSession, *, for_update: bool = False) -> list[Rule]:
    stmt = select(Rule).order_by(Rule.id)
    if for_update:
        stmt = stmt.with_for_update()
    return list((await session.scalars(stmt)).all())


async def load_rules(session: AsyncSession) -> list[RuleState]:
    return [to_rule_state(r) for r in await load_rule_rows(session)]


async def last_lifecycle_events(session: AsyncSession) -> dict[str, str]:
    """Latest lifecycle event per rule (drives Renewed / Restored).

    History has dates, not times: on the same day a human decision (revive/renew/lighten) always follows a
    sweep (lapse/escalate), so it wins the tie.
    """
    rank = {"lapsed": 0, "escalated": 0, "reassigned": 1, "renewed": 2, "lightened": 3, "revived": 4}
    rows = (
        await session.execute(
            select(RuleHistory.rule_id, RuleHistory.event, RuleHistory.event_date).where(
                RuleHistory.event.in_(LIFECYCLE_EVENTS)
            )
        )
    ).all()
    latest: dict[str, tuple[date, int, str]] = {}
    for rule_id, event, event_date in rows:
        key = (event_date, rank.get(event, 0), event)
        if rule_id not in latest or key > latest[rule_id]:
            latest[rule_id] = key
    return {rule_id: key[2] for rule_id, key in latest.items()}


async def sent_notification_keys(session: AsyncSession, rules: Sequence[RuleState]) -> set[str]:
    """Dedupe keys already stored, plus equivalents for seed notifications written before keys existed."""
    keys: set[str] = set()
    by_id = {r.id: r for r in rules}
    rows = (
        await session.execute(
            select(Notification.dedupe_key, Notification.kind, Notification.rule_id, Notification.user_id)
        )
    ).all()
    for key, kind, rule_id, user_id in rows:
        if key:
            keys.add(key)
            continue
        rule = by_id.get(rule_id or "")
        if rule is None:
            continue
        if kind in LEGACY_REMINDER_KINDS:
            keys.add(reminder_key(rule.id, rule.expiry_date, user_id, 14))
        elif kind in {"orphan", "orphaned"}:
            keys.add(orphaned_key(rule.id, rule.owner_user_id, user_id))
    flagged = (
        await session.execute(select(RuleHistory.rule_id).where(RuleHistory.event == "flagged_orphan"))
    ).scalars()
    for rule_id in flagged:
        rule = by_id.get(rule_id)
        if rule is not None:
            keys.add(orphaned_key(rule.id, rule.owner_user_id, CHIEF_ACTUARY_ID))
    return keys


async def reporters_by_rule(session: AsyncSession) -> dict[str, set[str]]:
    out: dict[str, set[str]] = defaultdict(set)
    for rule_id, user_id in (
        await session.execute(select(CostReport.rule_id, CostReport.reported_by).distinct())
    ).all():
        out[rule_id].add(user_id)
    return dict(out)


async def cost_report_facts(session: AsyncSession, rule_id: str | None = None) -> list[CostReportFact]:
    stmt = select(CostReport)
    if rule_id:
        stmt = stmt.where(CostReport.rule_id == rule_id)
    return [
        CostReportFact(c.rule_id, c.report_date, float(c.hours_lost), float(c.deal_value_lost), c.reported_by)
        for c in (await session.scalars(stmt)).all()
    ]


async def quote_impacts(session: AsyncSession, rule_id: str | None = None) -> list[QuoteImpact]:
    stmt = select(
        QuoteRule.quote_id,
        QuoteRule.rule_id,
        Quote.quote_date,
        Quote.outcome,
        QuoteRule.premium_impact,
        Quote.final_premium,
    ).join(Quote, Quote.id == QuoteRule.quote_id)
    if rule_id:
        stmt = stmt.where(QuoteRule.rule_id == rule_id)
    return [
        QuoteImpact(qid, rid, qd, outcome, float(impact), float(final))
        for qid, rid, qd, outcome, impact, final in (await session.execute(stmt)).all()
    ]


async def claim_facts(session: AsyncSession) -> list[ClaimFact]:
    return [
        ClaimFact(c.id, c.cause, c.loss_date, float(c.amount), c.building_id)
        for c in (await session.scalars(select(Claim))).all()
    ]


async def load_buildings(session: AsyncSession) -> dict[str, Building]:
    return {b.id: to_building(b) for b in (await session.scalars(select(BuildingRow).order_by(BuildingRow.id))).all()}


async def load_tenants(session: AsyncSession) -> dict[str, Tenant]:
    return {t.id: to_tenant(t) for t in (await session.scalars(select(TenantRow).order_by(TenantRow.id))).all()}


async def load_glm(session: AsyncSession) -> GlmTable:
    return {(f.factor, f.level): float(f.relativity) for f in (await session.scalars(select(GlmFactor))).all()}


async def claims_last_3y(session: AsyncSession, tenant_id: str, today: date) -> int:
    from app.domain.dates import add_months

    since = add_months(today, -36)
    return int(
        await session.scalar(
            select(func.count())
            .select_from(Claim)
            .where(Claim.tenant_id == tenant_id, Claim.loss_date > since, Claim.loss_date <= today)
        )
        or 0
    )


# ---------------------------------------------------------------- writers
def history_row(event: HistoryEvent, *, via: str | None = None) -> RuleHistory:
    details = event.details + (f" (by {via} viewing as this user)" if via else "")
    return RuleHistory(
        id=new_id("H"),
        rule_id=event.rule_id,
        event=event.event,
        actor_id=event.actor_id,
        event_date=event.event_date,
        details=details,
        is_seed=False,
    )


def notification_row(draft: NotificationDraft) -> Notification:
    return Notification(
        id=new_id("N"),
        user_id=draft.user_id,
        rule_id=draft.rule_id,
        kind=draft.kind,
        message=draft.message,
        created_on=draft.created_on,
        is_read=False,
        is_seed=False,
        dedupe_key=draft.dedupe_key,
    )


async def chief_actuary_ids(session: AsyncSession) -> list[str]:
    """Who receives Chief Actuary alerts: real people with that job; else the demo Chief Actuary while she
    exists; else the platform admins. Real people are preferred over demo people at every step."""
    people = (await session.scalars(select(User).where(User.status == "active").order_by(User.is_seed, User.id))).all()
    chiefs = [u for u in people if u.persona == "chief_actuary"]
    real = [u.id for u in chiefs if not u.is_seed]
    if real:
        return real
    if any(u.id == CHIEF_ACTUARY_ID for u in chiefs):
        return [CHIEF_ACTUARY_ID]
    admins = [u for u in people if u.role == "admin"]
    return [u.id for u in admins if not u.is_seed] or [u.id for u in admins]


async def add_notifications(session: AsyncSession, drafts: Iterable[NotificationDraft]) -> list[Notification]:
    """Store notifications. Drafts addressed to the Chief Actuary role go to whoever holds it now."""
    resolved: list[NotificationDraft] = []
    chiefs: list[str] | None = None
    for d in drafts:
        if d.user_id != CHIEF_ACTUARY_ID:
            resolved.append(d)
            continue
        chiefs = chiefs if chiefs is not None else await chief_actuary_ids(session)
        for i, uid in enumerate(chiefs):
            key = d.dedupe_key if i == 0 or d.dedupe_key is None else f"{d.dedupe_key}|{uid}"
            resolved.append(replace(d, user_id=uid, dedupe_key=key))
    seen: set[tuple[str, str | None, str, str]] = set()
    rows = []
    for d in resolved:
        k = (d.user_id, d.rule_id, d.kind, d.message)
        if k not in seen:
            seen.add(k)
            rows.append(notification_row(d))
    session.add_all(rows)
    return rows

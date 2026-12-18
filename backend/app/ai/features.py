"""The AI features. Deterministic numbers come from the domain/pricing code; the model only phrases, extracts and
grades. Every feature runs inside a trace (`traces` + `spans` + `llm_calls`)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import prompts
from app.ai.client import generate_object, generate_text
from app.ai.rag import format_context, retrieve
from app.ai.schemas import JustificationGrade, LighterRule, ParsedCostReport, RuleFinderResult
from app.db.models import Document, Quote, Rule, Tenant, User
from app.db.repo import load_buildings, load_glm, load_tenants
from app.domain.dates import add_months
from app.domain.double_charge import DoubleCharge, detect_double_charge
from app.domain.pricing import KNOWN_SCOPE_KEYS
from app.domain.scorecard import CLAIM_CAUSE_BY_RULE
from app.domain.types import RuleState
from app.errors import NotFound
from app.format import format_inr
from app.obs.tracing import span, start_trace
from app.services.graph import load_graph, serialize
from app.services.pricing import compare, lighter_version, load_book, portfolio_impact, rules_with
from app.services.rules_view import RuleContext, load_rule_context, summary


def _rule(rc: RuleContext, rule_id: str) -> RuleState:
    rule = rc.rule(rule_id.upper())
    if rule is None:
        raise NotFound(f"Rule {rule_id} does not exist.")
    return rule


def _related_claims(rc: RuleContext, rule: RuleState) -> list[str]:
    cause = CLAIM_CAUSE_BY_RULE.get(rule.id)
    if not cause:
        return []
    return [
        f"{c.id} {c.loss_date.isoformat()} {cause.replace('_', ' ')} {format_inr(c.amount)} ({c.building_id})"
        for c in sorted(rc.claims, key=lambda c: c.loss_date)
        if c.cause == cause and c.loss_date <= rc.today
    ]


def _rule_brief(rc: RuleContext, rule: RuleState) -> str:
    s = summary(rc, rule)
    card = rc.scorecard(rule)
    return json.dumps(
        {
            "id": rule.id,
            "title": rule.title,
            "description": rule.description,
            "tier": rule.tier,
            "effect": s["effect_label"],
            "scope": rule.scope,
            "status": s["display_status"],
            "expiry_date": rule.expiry_date.isoformat(),
            "owner": s["owner"]["name"] + (" (left the company)" if s["is_orphan"] else ""),
            "original_reason": rc.rows[rule.id].original_reason,
            "model_already_prices": rule.overlaps_glm_factor,
            "scorecard_last_12_months": {
                "hours_lost": card.hours_lost,
                "deal_value_lost": format_inr(card.deal_value_lost),
                "premium_added": format_inr(card.premium_added),
                "lost_quotes_with_rule": card.lost_quotes_with_rule,
                "quotes_affected": card.quotes_affected,
                "related_claims_since_created": card.related_claims_since_created,
                "related_claims_amount": format_inr(card.related_claims_amount),
                "verdict": card.verdict,
            },
            "related_claims_on_record": _related_claims(rc, rule) or "none recorded for this cause",
        },
        ensure_ascii=False,
        indent=1,
    )


def normalise_effect(rule: RuleState, value: float | None) -> float | None:
    """Models sometimes answer '15' meaning +15%. Multipliers and caps are ratios: convert percent-style values."""
    if value is None or rule.effect_type not in {"multiplier", "discount_cap"}:
        return value
    if value >= 3:  # no loading triples a premium: this is a percentage
        return round(1 + value / 100, 4) if rule.effect_type == "multiplier" else round(1 - value / 100, 4)
    return value


def unknown_scope_keys(scope: dict[str, Any]) -> list[str]:
    return sorted(k for k in scope if k not in KNOWN_SCOPE_KEYS)


async def _double_charge(session: AsyncSession, rc: RuleContext, rule: RuleState) -> DoubleCharge | None:
    return detect_double_charge(
        rule,
        (await load_buildings(session)).values(),
        (await load_tenants(session)).values(),
        await load_glm(session),
        rc.today,
    )


def _double_charge_table(dc: DoubleCharge) -> str:
    rows = [
        f"{r.building_name}: {dc.factor}={r.level}, model {r.model_relativity:.2f} "
        f"× rule {r.rule_factor:.2f} = {r.combined_load:.2f}"
        for r in dc.rows
    ]
    return "\n".join(rows) + f"\nSummary: {dc.worst_case}"


# ---------------------------------------------------------------- 1. Rule Finder
@dataclass
class RuleCandidate:
    title: str
    description: str
    rule_type: str
    tier: str
    effect_type: str
    effect_value: float | None
    scope: dict[str, Any]
    unknown_scope_keys: list[str]
    original_reason: str
    suggested_owner_role: str
    suggested_owner_id: str | None
    review_period_months: int
    suggested_expiry: date
    evidence_quote: str
    confidence: float


async def find_rules(session: AsyncSession, text: str, user_id: str, today: date) -> list[RuleCandidate]:
    async with start_trace("ai.rule_finder", user_id):
        result = await generate_object(
            feature="rule_finder",
            schema=RuleFinderResult,
            system=prompts.RULE_FINDER,
            user=f"DOCUMENT:\n{text}",
            user_id=user_id,
            reasoning_effort="low",
        )
        holders = {
            u.persona: u.id
            for u in (await session.scalars(select(User).where(User.status == "active", User.role == "owner"))).all()
        }
        out: list[RuleCandidate] = []
        for r in result.rules:
            scope = r.scope()
            out.append(
                RuleCandidate(
                    title=r.title,
                    description=r.description,
                    rule_type=r.rule_type,
                    tier=r.tier,
                    effect_type=r.effect_type,
                    effect_value=r.effect_value,
                    scope=scope,
                    unknown_scope_keys=unknown_scope_keys(scope),
                    original_reason=r.original_reason,
                    suggested_owner_role=r.suggested_owner_role,
                    suggested_owner_id=holders.get(r.suggested_owner_role),
                    review_period_months=r.suggested_review_months,
                    suggested_expiry=add_months(today, r.suggested_review_months),
                    evidence_quote=r.evidence_quote,
                    confidence=r.confidence,
                )
            )
        return out


# ---------------------------------------------------------------- 3. Justification Checker
async def check_justification(
    session: AsyncSession, rule_id: str, justification: str, user_id: str
) -> JustificationGrade:
    async with start_trace("ai.justification_check", user_id):
        rc = await load_rule_context(session)
        rule = _rule(rc, rule_id)
        dc = await _double_charge(session, rc, rule)
        docs = await retrieve(
            session, f"{rule.id} {rule.title} {rc.rows[rule.id].original_reason}", k=4, user_id=user_id
        )
        user = (
            f"TODAY: {rc.today.isoformat()}\n\nRULE AND SCORECARD:\n{_rule_brief(rc, rule)}\n\n"
            f"DOUBLE CHARGE CHECK:\n{_double_charge_table(dc) if dc else 'No overlap with a GLM factor.'}\n\n"
            f"SOURCES:\n{format_context(docs)}\n\nOWNER'S JUSTIFICATION:\n{justification}"
        )
        return await generate_object(
            feature="justification_checker",
            schema=JustificationGrade,
            system=prompts.JUSTIFICATION_CHECKER,
            user=user,
            user_id=user_id,
        )


# ---------------------------------------------------------------- 4. Double-Charge explainer
async def explain_double_charge(session: AsyncSession, rule_id: str, user_id: str) -> str | None:
    rc = await load_rule_context(session)
    rule = _rule(rc, rule_id)
    dc = await _double_charge(session, rc, rule)
    if dc is None:
        return None
    async with start_trace("ai.double_charge_explainer", user_id):
        return await generate_text(
            feature="double_charge_explainer",
            system=prompts.DOUBLE_CHARGE_EXPLAINER,
            user=f"Rule {rule.id}: {rule.title}\nGLM factor: {dc.factor}\n{_double_charge_table(dc)}",
            user_id=user_id,
        )


# ---------------------------------------------------------------- 5. Lighter-Rule Suggester
@dataclass
class LighterSuggestion:
    suggestion: LighterRule
    scope: dict[str, Any]
    unknown_scope_keys: list[str]
    premium_now: float
    premium_lighter: float
    saving_per_year: float
    tenants_affected_now: int
    tenants_affected_lighter: int


async def suggest_lighter(session: AsyncSession, rule_id: str, user_id: str) -> LighterSuggestion:
    async with start_trace("ai.lighter_rule", user_id):
        rc = await load_rule_context(session)
        rule = _rule(rc, rule_id)
        dc = await _double_charge(session, rc, rule)
        book = await load_book(session)
        tenants_in_scope = [
            t.company_name for t in book.tenants.values() if any(s.rule_id == rule.id for s in book.price(t).steps)
        ]
        building_facts = "; ".join(
            f"{b.name}: flood {b.flood_zone}, sprinkler last tested {b.sprinkler_last_tested}, "
            f"EV chargers {b.ev_chargers}"
            for b in book.buildings.values()
        )
        suggestion = await generate_object(
            feature="lighter_rule",
            schema=LighterRule,
            system=prompts.LIGHTER_RULE,
            user=(
                f"TODAY: {rc.today.isoformat()}\nRULE AND SCORECARD:\n{_rule_brief(rc, rule)}\n\n"
                f"CURRENT effect_type={rule.effect_type}, effect_value={rule.effect_value}. "
                "new_effect_value must use the same scale "
                "(multiplier 1.20 = +20%; sprinkler cap 0.90 = 10% credit).\n\n"
                f"DOUBLE CHARGE:\n{_double_charge_table(dc) if dc else 'none'}\n\n"
                f"TENANTS IT ADDS PREMIUM TO ({len(tenants_in_scope)}): {', '.join(tenants_in_scope[:30])}\n\n"
                f"BUILDINGS: {building_facts}"
            ),
            user_id=user_id,
        )
        scope = suggestion.scope()
        suggestion.new_effect_value = normalise_effect(rule, suggestion.new_effect_value)
        async with span("pricing.recompute", "internal", {"rule_id": rule.id}):
            lighter_rules = rules_with(book, rule.id, lambda r: lighter_version(r, suggestion.new_effect_value, scope))
            removed_rules = rules_with(book, rule.id, lambda _r: None)
            saving = compare(book, book.rules, lighter_rules)
            now = compare(book, book.rules, removed_rules)
            still = compare(book, lighter_rules, removed_rules)
        return LighterSuggestion(
            suggestion=suggestion,
            scope=scope,
            unknown_scope_keys=unknown_scope_keys(scope),
            premium_now=saving.premium_with,
            premium_lighter=saving.premium_without,
            saving_per_year=saving.difference,
            tenants_affected_now=now.tenants_affected,
            tenants_affected_lighter=still.tenants_affected,
        )


# ---------------------------------------------------------------- 6. What-If summary
@dataclass
class WhatIf:
    premium_removed_per_year: float
    tenants_affected: int
    quotes_lost_with_rule_12m: int
    quotes_that_would_have_won: list[str]
    hours_per_year: float
    narrative: str | None


async def what_if_lapse(session: AsyncSession, rule_id: str, user_id: str, *, narrative: bool = True) -> WhatIf:
    async with start_trace("ai.what_if_summary", user_id):
        rc = await load_rule_context(session)
        rule = _rule(rc, rule_id)
        book = await load_book(session)
        impact = portfolio_impact(book, rule.id, lambda _r: None)
        start = add_months(rc.today, -12)
        lost = [
            q
            for q in rc.impacts
            if q.rule_id == rule.id
            and q.outcome == "lost"
            and q.premium_impact > 0
            and start <= q.quote_date <= rc.today
        ]
        competitor = {
            q.id: float(q.competitor_premium)
            for q in (await session.scalars(select(Quote).where(Quote.id.in_([x.quote_id for x in lost])))).all()
            if q.competitor_premium is not None
        }
        would_win = sorted(
            q.quote_id
            for q in lost
            if q.quote_id in competitor and q.final_premium - q.premium_impact <= competitor[q.quote_id]
        )
        hours = rc.scorecard(rule).hours_lost
        result = WhatIf(impact.difference, impact.tenants_affected, len(lost), would_win, hours, None)
        if narrative:
            result.narrative = await generate_text(
                feature="what_if_summary",
                system=prompts.WHAT_IF,
                user=(
                    f"Rule {rule.id}: {rule.title} (tier {rule.tier}). "
                    f"Original reason: {rc.rows[rule.id].original_reason}\n"
                    f"If it lapses today: campus premium falls by {format_inr(impact.difference)} a year across "
                    f"{impact.tenants_affected} tenants. In the last 12 months it added premium to "
                    f"{len(lost)} quotes we lost; "
                    f"{len(would_win)} of them would have beaten the competitor's price without it. "
                    f"Staff reported {hours:g} hours lost to it in 12 months."
                ),
                user_id=user_id,
            )
        return result


# ---------------------------------------------------------------- 7. Cost Report Parser
@dataclass
class ParsedReport:
    parsed: ParsedCostReport
    rules: list[tuple[str, str]]


async def parse_cost_report(session: AsyncSession, text: str, user_id: str, today: date) -> ParsedReport:
    async with start_trace("ai.cost_report_parser", user_id):
        rules = (
            await session.scalars(select(Rule).where(Rule.status.in_(("active", "escalated"))).order_by(Rule.id))
        ).all()
        quotes = (
            await session.execute(
                select(Quote.id, Quote.quote_date, Quote.outcome, Quote.final_premium, Tenant.company_name)
                .join(Tenant, Tenant.id == Quote.tenant_id)
                .where(Quote.underwriter_id == user_id)
                .order_by(Quote.quote_date.desc())
                .limit(25)
            )
        ).all()
        rule_list = "\n".join(f"{r.id}: {r.title}" for r in rules)
        quote_list = (
            "\n".join(
                f"{q.id} {q.quote_date} {q.company_name} {q.outcome} ₹{float(q.final_premium):,.0f}" for q in quotes
            )
            or "none"
        )
        parsed = await generate_object(
            feature="cost_report_parser",
            schema=ParsedCostReport,
            system=prompts.COST_REPORT_PARSER,
            user=(
                f"TODAY: {today.isoformat()}\nRULES IN FORCE:\n{rule_list}\n\n"
                f"MY RECENT QUOTES:\n{quote_list}\n\nNOTE:\n{text}"
            ),
            user_id=user_id,
        )
        valid = {r.id: r.title for r in rules}
        parsed.rule_ids = [r for r in parsed.rule_ids if r in valid]
        if parsed.quote_id and parsed.quote_id not in {q.id for q in quotes}:
            exists = await session.get(Quote, parsed.quote_id)
            if exists is None:
                parsed.quote_id = None
        return ParsedReport(parsed, [(r, valid[r]) for r in parsed.rule_ids])


# ---------------------------------------------------------------- graph context (Ask Chesterton)
async def graph_context(session: AsyncSession, rc: RuleContext, rule_ids: list[str]) -> str:
    async with span("graph.context", "graph", {"rules": rule_ids}):
        graph = await load_graph(session, rc)
        return serialize(graph, rule_ids or None)


async def document_by_id(session: AsyncSession, doc_id: str) -> Document | None:
    return await session.get(Document, doc_id.upper())

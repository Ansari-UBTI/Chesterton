"""Rule lifecycle: display status, owner decisions, revival, reassignment and the lapse sweep.

Pure functions: `today` is always a parameter (the simulated business date), never the wall clock.
See `.claude/skills/rule-lifecycle`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date, timedelta
from enum import StrEnum
from typing import Any, Literal

from app.domain.dates import add_months, fmt_date
from app.domain.notifications import (
    escalated_key,
    lapsed_key,
    orphaned_key,
    reminders_due,
)
from app.domain.types import (
    CHIEF_ACTUARY_ID,
    SYSTEM_ACTOR,
    HistoryEvent,
    NotificationDraft,
    Person,
    RuleChange,
    RuleState,
    SweepResult,
)

EXPIRING_WITHIN_DAYS = 14
MIN_JUSTIFICATION_CHARS = 40
MIN_REVIVAL_REASON_CHARS = 20
ENFORCED_STATUSES = frozenset({"active", "escalated"})


class DisplayStatus(StrEnum):
    ACTIVE = "active"
    EXPIRING = "expiring"
    OVERDUE = "overdue"  # past expiry, waiting for the sweep (transitional)
    LAPSED = "lapsed"
    RENEWED = "renewed"
    ESCALATED = "escalated"
    ORPHANED = "orphaned"
    RESTORED = "restored"
    RETIRED = "retired"


class LifecycleError(Exception):
    """A business rule was broken (shown to the user as is)."""


class NotAllowedError(LifecycleError):
    """The actor may not do this to this rule."""


# ---------------------------------------------------------------- status
def days_until_expiry(rule: RuleState, today: date) -> int:
    return (rule.expiry_date - today).days


def is_orphan(owner: Person | None) -> bool:
    return owner is None or owner.has_left


def accountable_owner_id(rule: RuleState, owner: Person | None) -> str:
    """Who must stand behind the rule: its owner, or the Chief Actuary when the owner has left."""
    return CHIEF_ACTUARY_ID if is_orphan(owner) else rule.owner_user_id


def is_enforced(rule: RuleState) -> bool:
    """Lapsed and retired rules no longer apply; escalated critical rules stay enforced."""
    return rule.status in ENFORCED_STATUSES


def display_status(
    rule: RuleState,
    owner: Person | None,
    today: date,
    *,
    last_event: str | None = None,
    window_days: int = EXPIRING_WITHIN_DAYS,
) -> DisplayStatus:
    """Status shown in the UI, derived from the stored status, the owner and the simulated date.

    Priority: Lapsed, Escalated, Retired, Overdue, Orphaned, Expiring (≤ 14 days), Restored, Renewed, Active.
    `last_event` is the latest lifecycle event in the rule's history (e.g. 'revived', 'renewed').
    """
    if rule.status == "lapsed":
        return DisplayStatus.LAPSED
    if rule.status == "escalated":
        return DisplayStatus.ESCALATED
    if rule.status == "retired":
        return DisplayStatus.RETIRED
    days = days_until_expiry(rule, today)
    if days < 0:
        return DisplayStatus.OVERDUE
    if is_orphan(owner):
        return DisplayStatus.ORPHANED
    if days <= window_days:
        return DisplayStatus.EXPIRING
    if last_event == "revived":
        return DisplayStatus.RESTORED
    if rule.last_renewed_on is not None or last_event in {"renewed", "lightened"}:
        return DisplayStatus.RENEWED
    return DisplayStatus.ACTIVE


# ---------------------------------------------------------------- creation
@dataclass(frozen=True)
class RuleDraft:
    title: str
    owner_user_id: str | None
    original_reason: str | None
    expiry_date: date | None
    review_period_months: int = 6
    tier: str = "standard"


def validate_new_rule(draft: RuleDraft, owner: Person | None, today: date) -> None:
    """A rule can't exist without an owner, a reason and an expiry date."""
    problems: list[str] = []
    if not draft.title.strip():
        problems.append("A rule needs a title.")
    if not draft.owner_user_id:
        problems.append("A rule needs an owner.")
    elif owner is None:
        problems.append(f"Owner {draft.owner_user_id} does not exist.")
    elif owner.has_left:
        problems.append(f"{owner.name} has left the company and can't own a rule.")
    elif owner.role not in {"owner", "admin"}:
        problems.append(f"{owner.name} is not a rule owner.")
    if not (draft.original_reason or "").strip():
        problems.append("A rule needs a reason: why does this fence exist?")
    if draft.expiry_date is None:
        problems.append("A rule needs an expiry date.")
    elif draft.expiry_date <= today:
        problems.append("The expiry date must be after today.")
    elif draft.expiry_date > add_months(today, draft.review_period_months):
        problems.append(f"The expiry date can be at most {draft.review_period_months} months away.")
    if draft.tier not in {"critical", "standard", "light"}:
        problems.append("Tier must be critical, standard or light.")
    if not 1 <= draft.review_period_months <= 24:
        problems.append("Review period must be between 1 and 24 months.")
    if problems:
        raise LifecycleError(" ".join(problems))


# ---------------------------------------------------------------- permissions
def can_decide(rule: RuleState, owner: Person | None, actor: Person) -> bool:
    """Current (accountable) owner; the Chief Actuary for orphans and escalations; admins."""
    if rule.status == "retired" or actor.has_left:
        return False
    if actor.is_admin:
        return True
    if actor.role != "owner":
        return False
    if rule.status == "escalated":
        return actor.is_chief_actuary
    if is_orphan(owner):
        return actor.is_chief_actuary
    return actor.id == rule.owner_user_id


def _ensure_can_decide(rule: RuleState, owner: Person | None, actor: Person) -> None:
    if rule.status == "retired":
        raise LifecycleError(f"{rule.id} is retired; no decisions can be made on it.")
    if not can_decide(rule, owner, actor):
        if rule.status == "escalated":
            raise NotAllowedError(f"Only the Chief Actuary or an admin can decide on escalated rule {rule.id}.")
        raise NotAllowedError(f"Only the current owner of {rule.id} can justify or decide on it.")


def _ensure_before_expiry(rule: RuleState, today: date) -> None:
    """Owners act up to and including the expiry day. Escalated rules stay open to the Chief Actuary."""
    if rule.status == "lapsed":
        raise LifecycleError(f"{rule.id} has lapsed. Request a revival with a reason instead.")
    if rule.status == "active" and today > rule.expiry_date:
        raise LifecycleError(f"{rule.id} expired on {fmt_date(rule.expiry_date)}; it can no longer be justified.")


def _ensure_justification(text: str) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) < MIN_JUSTIFICATION_CHARS:
        raise LifecycleError(
            f"A justification needs at least {MIN_JUSTIFICATION_CHARS} characters: "
            "say what evidence still supports the rule."
        )
    return cleaned


def _ensure_months(rule: RuleState, months: int | None) -> int:
    if months is None or months < 1:
        raise LifecycleError("Choose how many months to renew for (at least 1).")
    if months > rule.review_period_months:
        raise LifecycleError(
            f"{rule.id} can be renewed for at most {rule.review_period_months} months (its review period)."
        )
    return months


# ---------------------------------------------------------------- decisions
DecisionKind = Literal["justify", "renew", "lighten", "let_lapse"]


@dataclass(frozen=True)
class LighterChange:
    effect_value: float | None = None
    scope: dict[str, Any] | None = None
    description: str | None = None
    title: str | None = None


@dataclass(frozen=True)
class Decision:
    kind: DecisionKind
    justification: str
    months: int | None = None
    lighter: LighterChange | None = None


@dataclass(frozen=True)
class DecisionOutcome:
    rule: RuleState
    event: HistoryEvent
    review_decision: str  # pending | renew | lighten | let_lapse
    justification: str
    new_expiry: date | None = None
    notifications: tuple[NotificationDraft, ...] = ()


def decide(rule: RuleState, owner: Person | None, actor: Person, decision: Decision, today: date) -> DecisionOutcome:
    """Apply an owner decision. AI grades never block: humans decide."""
    _ensure_can_decide(rule, owner, actor)
    _ensure_before_expiry(rule, today)

    if decision.kind == "let_lapse":
        reason = " ".join(decision.justification.split()) or "Owner decided the rule is no longer needed."
        updated = replace(rule, status="lapsed", lapsed_on=today)
        event = HistoryEvent(rule.id, "lapsed", actor.id, today, f"Owner let the rule lapse. {reason}")
        return DecisionOutcome(updated, event, "let_lapse", reason)

    justification = _ensure_justification(decision.justification)

    if decision.kind == "justify":
        event = HistoryEvent(
            rule.id, "justification_submitted", actor.id, today, "Justification submitted. Decision pending."
        )
        return DecisionOutcome(rule, event, "pending", justification)

    months = _ensure_months(rule, decision.months)
    new_expiry = add_months(today, months)

    if decision.kind == "renew":
        updated = replace(rule, status="active", expiry_date=new_expiry, last_renewed_on=today, lapsed_on=None)
        event = HistoryEvent(rule.id, "renewed", actor.id, today, f"Renewed to {new_expiry.isoformat()}.")
        return DecisionOutcome(updated, event, "renew", justification, new_expiry)

    change = decision.lighter
    if change is None:
        raise LifecycleError("Describe the lighter version of the rule.")
    updated = replace(
        rule,
        status="active",
        expiry_date=new_expiry,
        last_renewed_on=today,
        lapsed_on=None,
        effect_value=change.effect_value if change.effect_value is not None else rule.effect_value,
        scope=change.scope if change.scope is not None else rule.scope,
        description=change.description or rule.description,
        title=change.title or rule.title,
    )
    details = (
        f"Lightened and renewed to {new_expiry.isoformat()}. "
        f"Before: effect {rule.effect_value}, scope {rule.scope}. "
        f"After: effect {updated.effect_value}, scope {updated.scope}."
    )
    event = HistoryEvent(rule.id, "lightened", actor.id, today, details)
    return DecisionOutcome(updated, event, "lighten", justification, new_expiry)


def revive(
    rule: RuleState, owner: Person | None, actor: Person, reason: str, months: int, today: date
) -> DecisionOutcome:
    """Bring a lapsed rule back with a reason and a new expiry (≤ its review period)."""
    if rule.status != "lapsed":
        raise LifecycleError(f"Only lapsed rules can be restored; {rule.id} is {rule.status}.")
    if not (
        actor.is_admin
        or (actor.role == "owner" and (actor.id == accountable_owner_id(rule, owner) or actor.is_chief_actuary))
    ):
        raise NotAllowedError(f"Only the owner of {rule.id}, the Chief Actuary or an admin can restore it.")
    cleaned = " ".join(reason.split())
    if len(cleaned) < MIN_REVIVAL_REASON_CHARS:
        raise LifecycleError(f"Restoring a rule needs a reason of at least {MIN_REVIVAL_REASON_CHARS} characters.")
    months = _ensure_months(rule, months)
    new_expiry = add_months(today, months)
    updated = replace(rule, status="active", lapsed_on=None, expiry_date=new_expiry, last_renewed_on=today)
    event = HistoryEvent(
        rule.id, "revived", actor.id, today, f"Restored until {new_expiry.isoformat()}. Reason: {cleaned}"
    )
    return DecisionOutcome(updated, event, "renew", cleaned, new_expiry)


def request_revival(
    rule: RuleState, owner: Person | None, requester: Person, reason: str, today: date
) -> tuple[HistoryEvent, NotificationDraft]:
    """Anyone can ask for a lapsed rule back; the owner (or Chief Actuary) decides."""
    if rule.status != "lapsed":
        raise LifecycleError(f"{rule.id} is not lapsed, so there is nothing to restore.")
    cleaned = " ".join(reason.split())
    if len(cleaned) < MIN_REVIVAL_REASON_CHARS:
        raise LifecycleError(f"Say why it is needed again (at least {MIN_REVIVAL_REASON_CHARS} characters).")
    event = HistoryEvent(
        rule.id, "revival_requested", requester.id, today, f"{requester.name} asked to restore it: {cleaned}"
    )
    note = NotificationDraft(
        user_id=accountable_owner_id(rule, owner),
        rule_id=rule.id,
        kind="revival_requested",
        message=f'{requester.name} asked to restore lapsed rule {rule.id}: "{cleaned}"',
        created_on=today,
    )
    return event, note


def reassign(
    rule: RuleState, owner: Person | None, actor: Person, new_owner: Person, today: date
) -> tuple[RuleState, HistoryEvent, NotificationDraft]:
    """Chief Actuary or admin hands a rule to a new (active) owner."""
    if not (actor.is_admin or (actor.role == "owner" and actor.is_chief_actuary)):
        raise NotAllowedError("Only the Chief Actuary or an admin can reassign rules.")
    if rule.status == "retired":
        raise LifecycleError(f"{rule.id} is retired.")
    if new_owner.has_left or new_owner.role not in {"owner", "admin"}:
        raise LifecycleError(f"{new_owner.name} can't own rules.")
    if new_owner.id == rule.owner_user_id:
        raise LifecycleError(f"{new_owner.name} already owns {rule.id}.")
    former = owner.name + (" (left)" if owner and owner.has_left else "") if owner else rule.owner_user_id
    updated = replace(rule, owner_user_id=new_owner.id)
    event = HistoryEvent(rule.id, "reassigned", actor.id, today, f"Handed over from {former} to {new_owner.name}.")
    note = NotificationDraft(
        user_id=new_owner.id,
        rule_id=rule.id,
        kind="reassigned",
        message=(
            f'{actor.name} made you the owner of {rule.id} "{rule.title}". It expires on {fmt_date(rule.expiry_date)}.'
        ),
        created_on=today,
    )
    return updated, event, note


# ---------------------------------------------------------------- sweep
def run_sweep(
    rules: Iterable[RuleState],
    people: Mapping[str, Person],
    today: date,
    *,
    sent_keys: set[str] | None = None,
    reporters: Mapping[str, set[str]] | None = None,
) -> SweepResult:
    """Lapse unjustified standard/light rules, escalate critical ones, flag orphans, send reminders.

    Idempotent: re-running with the applied result (new statuses + stored dedupe keys) changes nothing.
    """
    sent = set(sent_keys or ())
    reporters = reporters or {}
    result = SweepResult()
    current: list[RuleState] = []

    def notify(draft: NotificationDraft) -> None:
        if draft.dedupe_key and draft.dedupe_key in sent:
            return
        if draft.dedupe_key:
            sent.add(draft.dedupe_key)
        result.notifications.append(draft)

    for rule in sorted(rules, key=lambda r: r.id):
        owner = people.get(rule.owner_user_id)
        accountable = accountable_owner_id(rule, owner)

        if rule.status == "active" and rule.expiry_date < today:
            if rule.is_critical:
                updated = replace(rule, status="escalated")
                result.changes.append(RuleChange(rule.id, rule.status, "escalated", updated))
                result.events.append(
                    HistoryEvent(
                        rule.id,
                        "escalated",
                        SYSTEM_ACTOR,
                        today,
                        f"Critical rule not renewed by {fmt_date(rule.expiry_date)}. "
                        "Escalated to the Chief Actuary; still enforced.",
                    )
                )
                for user_id in dict.fromkeys([CHIEF_ACTUARY_ID, accountable]):
                    notify(
                        NotificationDraft(
                            user_id=user_id,
                            rule_id=rule.id,
                            kind="escalated",
                            message=(
                                f'Critical rule {rule.id} "{rule.title}" expired on '
                                f"{fmt_date(rule.expiry_date)} without renewal. "
                                "It has been escalated to the Chief Actuary and stays enforced "
                                "until a decision is made."
                            ),
                            created_on=today,
                            dedupe_key=escalated_key(rule.id, rule.expiry_date, user_id),
                        )
                    )
                current.append(updated)
                continue

            lapsed_on = rule.expiry_date + timedelta(days=1)
            updated = replace(rule, status="lapsed", lapsed_on=lapsed_on)
            result.changes.append(RuleChange(rule.id, rule.status, "lapsed", updated))
            result.events.append(
                HistoryEvent(
                    rule.id,
                    "lapsed",
                    SYSTEM_ACTOR,
                    today,
                    f"Not justified before expiry {rule.expiry_date.isoformat()}. "
                    f"Rule lapsed automatically on {lapsed_on.isoformat()}.",
                )
            )
            notify(
                NotificationDraft(
                    user_id=accountable,
                    rule_id=rule.id,
                    kind="lapsed",
                    message=(
                        f"{rule.id} has lapsed: nobody stood behind it before {fmt_date(rule.expiry_date)}. "
                        "It no longer applies to quotes. It stays on record and can be restored with a reason."
                    ),
                    created_on=today,
                    dedupe_key=lapsed_key(rule.id, lapsed_on, accountable),
                )
            )
            for staff_id in sorted(reporters.get(rule.id, set()) - {accountable}):
                notify(
                    NotificationDraft(
                        user_id=staff_id,
                        rule_id=rule.id,
                        kind="good_news",
                        message=(
                            f'Good news: {rule.id} "{rule.title}" no longer applies. '
                            "Thanks for reporting what it cost you."
                        ),
                        created_on=today,
                        dedupe_key=lapsed_key(rule.id, lapsed_on, staff_id),
                    )
                )
            current.append(updated)
            continue

        if is_enforced(rule) and is_orphan(owner):
            key = orphaned_key(rule.id, rule.owner_user_id, CHIEF_ACTUARY_ID)
            if key not in sent:
                name = owner.name if owner else rule.owner_user_id
                result.events.append(
                    HistoryEvent(
                        rule.id,
                        "flagged_orphan",
                        SYSTEM_ACTOR,
                        today,
                        f"Owner {name} has left the company. Accountability passes to the Chief Actuary.",
                    )
                )
                notify(
                    NotificationDraft(
                        user_id=CHIEF_ACTUARY_ID,
                        rule_id=rule.id,
                        kind="orphaned",
                        message=(
                            f"{rule.id} has no active owner ({name} left). It is now yours: reassign it or justify it "
                            f"before {fmt_date(rule.expiry_date)}, or it will "
                            + ("be escalated." if rule.is_critical else "lapse.")
                        ),
                        created_on=today,
                        dedupe_key=key,
                    )
                )
        current.append(rule)

    for draft in reminders_due(current, people, today, sent):
        notify(draft)
    return result


def apply_sweep(rules: Iterable[RuleState], result: SweepResult) -> list[RuleState]:
    """Rules after the sweep's changes (helper for callers and tests)."""
    changed = {c.rule_id: c.rule for c in result.changes}
    return [changed.get(r.id, r) for r in rules]

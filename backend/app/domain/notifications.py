"""Owner notifications: reminder timing, event messages and the (simulated) email preview.

Pure: callers pass `today` and the dedupe keys already stored, and get drafts back.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date

from app.domain.dates import fmt_date, plural
from app.domain.types import CHIEF_ACTUARY_ID, NotificationDraft, Person, RuleState

REMINDER_DAYS: tuple[int, ...] = (14, 7, 1)
"""Owner reminders go out when a rule is this many days (or fewer) from expiry."""

REMINDER_KINDS = {14: "reminder_14", 7: "reminder_7", 1: "reminder_1"}
LEGACY_REMINDER_KINDS = frozenset({"expiring", "expiring_critical"})  # seed data, treated as the 14-day reminder


def reminder_key(rule_id: str, expiry: date, user_id: str, threshold: int) -> str:
    return f"reminder:{rule_id}:{expiry.isoformat()}:{user_id}:{threshold}"


def lapsed_key(rule_id: str, lapsed_on: date, user_id: str) -> str:
    return f"lapsed:{rule_id}:{lapsed_on.isoformat()}:{user_id}"


def escalated_key(rule_id: str, expiry: date, user_id: str) -> str:
    return f"escalated:{rule_id}:{expiry.isoformat()}:{user_id}"


def orphaned_key(rule_id: str, former_owner_id: str, user_id: str) -> str:
    return f"orphaned:{rule_id}:{former_owner_id}:{user_id}"


def due_threshold(days_left: int) -> int | None:
    """The tightest reminder threshold reached (14, 7 or 1), or None (too early, or already expired)."""
    if days_left < 0:
        return None
    reached = [t for t in REMINDER_DAYS if days_left <= t]
    return min(reached) if reached else None


def reminder_recipients(rule: RuleState, owner: Person | None) -> list[str]:
    """Owner, or the Chief Actuary for orphans; critical rules always also notify the Chief Actuary."""
    accountable = CHIEF_ACTUARY_ID if owner is None or owner.has_left else owner.id
    recipients = [accountable]
    if rule.is_critical and CHIEF_ACTUARY_ID not in recipients:
        recipients.append(CHIEF_ACTUARY_ID)
    return recipients


def reminder_message(rule: RuleState, days_left: int, *, orphan_owner: Person | None = None) -> str:
    when = "today" if days_left == 0 else f"in {plural(days_left, 'day')}"
    consequence = (
        "it will be escalated to the Chief Actuary and stay enforced"
        if rule.is_critical
        else "it will lapse and stop applying to quotes"
    )
    prefix = f"{orphan_owner.name} has left, so this is now yours. " if orphan_owner else ""
    return (
        f'{prefix}{rule.id} "{rule.title}" expires {when} ({fmt_date(rule.expiry_date)}). '
        f"Justify it before then, or {consequence}."
    )


def reminders_due(
    rules: Iterable[RuleState],
    people: Mapping[str, Person],
    today: date,
    sent_keys: set[str],
) -> list[NotificationDraft]:
    """Expiry reminders at 14, 7 and 1 day(s) before expiry for rules still in force.

    When the simulated date jumps over several thresholds, only the tightest one is sent, and a larger
    threshold is never sent after a smaller one for the same expiry date.
    """
    drafts: list[NotificationDraft] = []
    for rule in rules:
        if rule.status != "active":
            continue
        days_left = (rule.expiry_date - today).days
        threshold = due_threshold(days_left)
        if threshold is None:
            continue
        owner = people.get(rule.owner_user_id)
        for user_id in reminder_recipients(rule, owner):
            already = any(
                reminder_key(rule.id, rule.expiry_date, user_id, t) in sent_keys
                for t in REMINDER_DAYS
                if t <= threshold
            )
            if already:
                continue
            drafts.append(
                NotificationDraft(
                    user_id=user_id,
                    rule_id=rule.id,
                    kind=REMINDER_KINDS[threshold],
                    message=reminder_message(rule, days_left, orphan_owner=owner if owner and owner.has_left else None),
                    created_on=today,
                    dedupe_key=reminder_key(rule.id, rule.expiry_date, user_id, threshold),
                )
            )
    return drafts


# ---------------------------------------------------------------- email preview (simulated, never sent)
@dataclass(frozen=True)
class EmailPreview:
    to_name: str
    to_email: str
    subject: str
    preheader: str
    heading: str
    body: list[str]
    cta_label: str
    cta_path: str
    footer: str


_SUBJECTS = {
    "reminder_14": "Action needed: {rule} expires in 14 days or less",
    "reminder_7": "Reminder: {rule} expires within a week",
    "reminder_1": "Last call: {rule} expires tomorrow or today",
    "expiring": "Action needed: {rule} is expiring",
    "expiring_critical": "Critical rule {rule} is expiring",
    "lapsed": "{rule} has lapsed",
    "escalated": "Escalated to you: critical rule {rule}",
    "orphaned": "{rule} has no owner: it is now yours",
    "orphan": "{rule} has no owner: it is now yours",
    "reassigned": "You now own {rule}",
    "revival_requested": "Revival requested for {rule}",
    "revived": "{rule} has been restored",
    "good_news": "Good news: {rule} no longer applies",
}

_CTA = {
    "reminder_14": "Justify or decide",
    "reminder_7": "Justify or decide",
    "reminder_1": "Justify or decide",
    "expiring": "Justify or decide",
    "expiring_critical": "Review the rule",
    "escalated": "Decide the escalation",
    "orphaned": "Reassign or justify",
    "orphan": "Reassign or justify",
    "revival_requested": "Review the request",
}


def email_subject(kind: str, rule_id: str | None) -> str:
    template = _SUBJECTS.get(kind, "Chesterton update on {rule}")
    return template.format(rule=rule_id or "your rules")


def render_email(
    *, kind: str, message: str, rule_id: str | None, rule_title: str | None, recipient: Person, email: str
) -> EmailPreview:
    """A formatted email for the preview dialog. Chesterton never sends email: this is a simulation."""
    subject = email_subject(kind, rule_id)
    heading = f"{rule_id}: {rule_title}" if rule_id and rule_title else subject
    return EmailPreview(
        to_name=recipient.name,
        to_email=email,
        subject=subject,
        preheader=message[:110],
        heading=heading,
        body=[
            f"Hi {recipient.name.split(' ')[0]},",
            message,
            "Every rule is a fence. Find out why it's there, or let it go.",
        ],
        cta_label=_CTA.get(kind, "Open in Chesterton"),
        cta_path=f"/rules/{rule_id}" if rule_id else "/inbox",
        footer="Simulated email preview. Chesterton does not send email. Shield General Insurance · demo data only.",
    )

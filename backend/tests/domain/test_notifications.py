"""Owner reminders at 14, 7 and 1 day(s) before expiry, and the simulated email preview."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

from app.domain.notifications import due_threshold, reminder_key, reminders_due, render_email
from app.domain.types import NotificationDraft
from tests.domain.fixtures import PEOPLE, RULES

R03 = RULES["R03"]  # standard, owner Arjun, expires 10 Jan 2027
EXPIRY = R03.expiry_date


def on(days_before: int, rule_id: str = "R03", sent: set[str] | None = None) -> list[NotificationDraft]:
    rule = RULES[rule_id]
    return reminders_due([rule], PEOPLE, rule.expiry_date - timedelta(days=days_before), sent or set())


def test_no_reminder_15_days_before_expiry() -> None:
    assert on(15) == []


def test_sends_the_14_day_reminder_exactly_14_days_before_expiry() -> None:
    [note] = on(14)
    assert (note.user_id, note.kind) == ("U05", "reminder_14")
    assert "in 14 days" in note.message


def test_sends_the_7_day_reminder_exactly_7_days_before_expiry() -> None:
    [note] = on(7, sent={reminder_key("R03", EXPIRY, "U05", 14)})
    assert note.kind == "reminder_7"


def test_sends_the_1_day_reminder_the_day_before_expiry() -> None:
    [note] = on(1, sent={reminder_key("R03", EXPIRY, "U05", 14), reminder_key("R03", EXPIRY, "U05", 7)})
    assert note.kind == "reminder_1"
    assert "in 1 day " in note.message


def test_on_the_expiry_day_itself_the_last_reminder_says_today() -> None:
    [note] = on(0)
    assert note.kind == "reminder_1"
    assert "expires today" in note.message


def test_no_reminder_the_day_after_expiry() -> None:
    assert on(-1) == []
    assert due_threshold(-1) is None


def test_a_reminder_is_not_sent_twice() -> None:
    [note] = on(10)
    assert on(9, sent={note.dedupe_key or ""}) == []


def test_jumping_past_several_thresholds_sends_only_the_tightest_and_never_an_earlier_one_later() -> None:
    [note] = on(5)
    assert note.kind == "reminder_7"
    assert on(3, sent={note.dedupe_key or ""}) == []


def test_reminders_start_again_after_a_renewal_moves_the_expiry() -> None:
    renewed = replace(R03, expiry_date=date(2028, 1, 10))
    sent = {reminder_key("R03", EXPIRY, "U05", 1)}
    [note] = reminders_due([renewed], PEOPLE, date(2027, 12, 30), sent)
    assert note.kind == "reminder_14"


def test_orphan_rule_reminders_go_to_the_chief_actuary() -> None:
    [note] = on(13, "R01")
    assert note.user_id == "U07"
    assert "Vikram Sethi has left" in note.message


def test_critical_rule_reminders_also_go_to_the_chief_actuary() -> None:
    critical = replace(RULES["R06"], owner_user_id="U05")
    notes = reminders_due([critical], PEOPLE, critical.expiry_date - timedelta(days=7), set())
    assert {n.user_id for n in notes} == {"U05", "U07"}
    assert all("escalated" in n.message for n in notes)


def test_lapsed_rules_get_no_reminders() -> None:
    assert reminders_due([RULES["R13"]], PEOPLE, date(2026, 10, 30), set()) == []


def test_email_preview_is_a_formatted_simulated_email_linking_to_the_rule() -> None:
    [note] = on(7)
    email = render_email(
        kind=note.kind,
        message=note.message,
        rule_id="R03",
        rule_title=R03.title,
        recipient=PEOPLE["U05"],
        email="arjun.menon@shieldgeneral.demo",
    )
    assert email.subject == "Reminder: R03 expires within a week"
    assert email.cta_path == "/rules/R03"
    assert email.body[0] == "Hi Arjun,"
    assert "does not send email" in email.footer

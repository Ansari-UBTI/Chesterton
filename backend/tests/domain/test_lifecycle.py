"""Rule lifecycle: statuses, creation, decisions, revival, orphans and the lapse sweep."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from app.domain.lifecycle import (
    Decision,
    DisplayStatus,
    LifecycleError,
    LighterChange,
    NotAllowedError,
    RuleDraft,
    accountable_owner_id,
    apply_sweep,
    can_decide,
    decide,
    display_status,
    reassign,
    request_revival,
    revive,
    run_sweep,
    validate_new_rule,
)
from tests.domain.fixtures import DEMO_TARGET, PEOPLE, RULES, SEED_TODAY

ARJUN, LAKSHMI, MEENA, VIKRAM, PRIYA, ADMIN = (PEOPLE[i] for i in ("U05", "U06", "U07", "U08", "U01", "U10"))
STRONG = "EV chargers doubled in 2026 and the GLM still has no EV variable; one EV fire cost ₹1.6 Cr."


def status_of(rule_id: str, today: date, **kw: object) -> DisplayStatus:
    rule = RULES[rule_id]
    return display_status(rule, PEOPLE.get(rule.owner_user_id), today, **kw)  # type: ignore[arg-type]


# ---------------------------------------------------------------- display status
class TestDisplayStatus:
    def test_seed_day_shows_r04_and_r06_expiring_r01_orphaned_r13_lapsed(self) -> None:
        assert status_of("R04", SEED_TODAY) is DisplayStatus.EXPIRING
        assert status_of("R06", SEED_TODAY) is DisplayStatus.EXPIRING
        assert status_of("R01", SEED_TODAY) is DisplayStatus.ORPHANED
        assert status_of("R13", SEED_TODAY) is DisplayStatus.LAPSED

    def test_a_rule_exactly_14_days_from_expiry_is_expiring(self) -> None:
        assert status_of("R03", date(2026, 12, 27)) is DisplayStatus.EXPIRING  # expires 10 Jan

    def test_a_rule_15_days_from_expiry_is_still_active(self) -> None:
        assert status_of("R03", date(2026, 12, 26)) is DisplayStatus.ACTIVE

    def test_a_rule_on_its_expiry_day_is_expiring_not_overdue(self) -> None:
        assert status_of("R04", date(2026, 12, 30)) is DisplayStatus.EXPIRING

    def test_a_rule_the_day_after_expiry_is_overdue_until_the_sweep_runs(self) -> None:
        assert status_of("R04", date(2026, 12, 31)) is DisplayStatus.OVERDUE

    def test_a_renewed_rule_outside_the_window_shows_renewed(self) -> None:
        assert status_of("R07", SEED_TODAY) is DisplayStatus.RENEWED

    def test_a_revived_rule_shows_restored(self) -> None:
        assert status_of("R07", SEED_TODAY, last_event="revived") is DisplayStatus.RESTORED

    def test_stored_escalated_shows_escalated(self) -> None:
        rule = replace(RULES["R06"], status="escalated")
        assert display_status(rule, MEENA, DEMO_TARGET) is DisplayStatus.ESCALATED


# ---------------------------------------------------------------- creation
class TestCreation:
    def draft(self, **kw: object) -> RuleDraft:
        base: dict[str, object] = {
            "title": "+15% aerosol stock loading",
            "owner_user_id": "U05",
            "original_reason": "Aerosol stock fire at a Hub shop in 2025.",
            "expiry_date": date(2027, 6, 1),
            "review_period_months": 6,
        }
        base.update(kw)
        return RuleDraft(**base)  # type: ignore[arg-type]

    def test_accepts_a_rule_with_owner_reason_and_expiry(self) -> None:
        validate_new_rule(self.draft(), ARJUN, SEED_TODAY)

    @pytest.mark.parametrize(
        ("change", "owner", "message"),
        [
            ({"owner_user_id": None}, None, "needs an owner"),
            ({"original_reason": "  "}, ARJUN, "needs a reason"),
            ({"expiry_date": None}, ARJUN, "needs an expiry date"),
            ({"expiry_date": SEED_TODAY}, ARJUN, "after today"),
            ({"owner_user_id": "U08"}, VIKRAM, "has left"),
            ({"owner_user_id": "U01"}, PRIYA, "not a rule owner"),
        ],
    )
    def test_rejects_a_rule_without_owner_reason_or_expiry(
        self, change: dict[str, object], owner: object, message: str
    ) -> None:
        with pytest.raises(LifecycleError, match=message):
            validate_new_rule(self.draft(**change), owner, SEED_TODAY)  # type: ignore[arg-type]


# ---------------------------------------------------------------- permissions + decisions
class TestDecisions:
    def test_only_the_owner_chief_actuary_for_orphans_or_admin_can_decide(self) -> None:
        r04, r01 = RULES["R04"], RULES["R01"]
        assert can_decide(r04, ARJUN, ARJUN)
        assert can_decide(r04, ARJUN, ADMIN)
        assert not can_decide(r04, ARJUN, PRIYA)  # staff
        assert not can_decide(r04, ARJUN, LAKSHMI)  # another owner
        assert not can_decide(r04, ARJUN, MEENA)  # chief actuary, but R04 has an active owner
        assert can_decide(r01, VIKRAM, MEENA)  # orphan → chief actuary
        assert not can_decide(r01, VIKRAM, ARJUN)

    def test_a_real_chief_actuary_takes_over_orphans_not_just_the_demo_one(self) -> None:
        real_chief = replace(MEENA, id="U12", name="Real Chief", is_seed=False)
        assert can_decide(RULES["R01"], VIKRAM, real_chief)
        assert not can_decide(RULES["R04"], ARJUN, real_chief)  # R04 still has an active owner
        lapsed = replace(RULES["R13"], status="lapsed")
        out = revive(lapsed, PEOPLE["U06"], real_chief, "Needed again after a disputed e-signature.", 3, SEED_TODAY)
        assert out.rule.status == "active"

    def test_staff_cannot_renew(self) -> None:
        with pytest.raises(NotAllowedError):
            decide(RULES["R04"], ARJUN, PRIYA, Decision("renew", STRONG, 3), SEED_TODAY)

    def test_renewal_before_expiry_keeps_the_rule_active_with_expiry_today_plus_months(self) -> None:
        out = decide(RULES["R03"], ARJUN, ARJUN, Decision("renew", STRONG, 12), SEED_TODAY)
        assert out.rule.status == "active"
        assert out.rule.expiry_date == date(2027, 12, 18)
        assert out.rule.last_renewed_on == SEED_TODAY
        assert out.event.event == "renewed"
        assert out.review_decision == "renew"

    def test_renewal_on_the_expiry_day_itself_is_allowed(self) -> None:
        out = decide(RULES["R04"], ARJUN, ARJUN, Decision("renew", STRONG, 3), date(2026, 12, 30))
        assert out.rule.expiry_date == date(2027, 3, 30)

    def test_renewal_the_day_after_expiry_is_rejected(self) -> None:
        with pytest.raises(LifecycleError, match="expired"):
            decide(RULES["R04"], ARJUN, ARJUN, Decision("renew", STRONG, 3), date(2026, 12, 31))

    def test_justifying_after_expiry_is_rejected(self) -> None:
        with pytest.raises(LifecycleError, match="expired"):
            decide(RULES["R04"], ARJUN, ARJUN, Decision("justify", STRONG), date(2026, 12, 31))

    def test_renewal_longer_than_the_review_period_is_rejected(self) -> None:
        with pytest.raises(LifecycleError, match="at most 3 months"):
            decide(RULES["R04"], ARJUN, ARJUN, Decision("renew", STRONG, 4), SEED_TODAY)

    def test_a_justification_shorter_than_40_characters_is_rejected(self) -> None:
        with pytest.raises(LifecycleError, match="40 characters"):
            decide(RULES["R04"], ARJUN, ARJUN, Decision("renew", "Still needed, trust me.", 3), SEED_TODAY)

    def test_submitting_a_justification_leaves_the_decision_pending(self) -> None:
        out = decide(RULES["R04"], ARJUN, ARJUN, Decision("justify", STRONG), SEED_TODAY)
        assert out.review_decision == "pending"
        assert out.rule == RULES["R04"]

    def test_letting_a_rule_lapse_lapses_it_today(self) -> None:
        out = decide(RULES["R04"], ARJUN, ARJUN, Decision("let_lapse", ""), SEED_TODAY)
        assert (out.rule.status, out.rule.lapsed_on) == ("lapsed", SEED_TODAY)

    def test_lightening_renews_with_the_new_effect_and_scope(self) -> None:
        lighter = LighterChange(effect_value=1.20, scope={"has_server_room": True, "has_gas_suppression": False})
        out = decide(RULES["R02"], ARJUN, ARJUN, Decision("lighten", STRONG, 6, lighter), SEED_TODAY)
        assert out.rule.effect_value == 1.20
        assert out.rule.scope == {"has_server_room": True, "has_gas_suppression": False}
        assert out.rule.expiry_date == date(2027, 6, 18)
        assert out.event.event == "lightened"

    def test_the_chief_actuary_can_renew_an_escalated_critical_rule(self) -> None:
        escalated = replace(RULES["R06"], status="escalated")
        out = decide(escalated, MEENA, MEENA, Decision("renew", STRONG, 12), DEMO_TARGET)
        assert out.rule.status == "active"
        assert out.rule.expiry_date == date(2028, 1, 1)


# ---------------------------------------------------------------- orphans + reassignment
class TestOrphans:
    def test_a_rule_whose_owner_left_is_orphaned_and_accountable_to_the_chief_actuary(self) -> None:
        assert accountable_owner_id(RULES["R01"], VIKRAM) == "U07"
        assert accountable_owner_id(RULES["R04"], ARJUN) == "U05"

    def test_the_sweep_flags_a_new_orphan_and_notifies_the_chief_actuary_once(self) -> None:
        left = replace(ARJUN, status="left")
        people = {**PEOPLE, "U05": left}
        first = run_sweep([RULES["R12"]], people, SEED_TODAY)
        assert [(e.rule_id, e.event) for e in first.events] == [("R12", "flagged_orphan")]
        assert [(n.user_id, n.kind) for n in first.notifications] == [("U07", "orphaned")]
        keys = {n.dedupe_key for n in first.notifications if n.dedupe_key}
        assert run_sweep([RULES["R12"]], people, SEED_TODAY, sent_keys=keys).notifications == []

    def test_only_the_chief_actuary_or_admin_can_reassign(self) -> None:
        with pytest.raises(NotAllowedError):
            reassign(RULES["R01"], VIKRAM, ARJUN, ARJUN, SEED_TODAY)
        rule, event, note = reassign(RULES["R01"], VIKRAM, MEENA, ARJUN, SEED_TODAY)
        assert rule.owner_user_id == "U05"
        assert event.event == "reassigned"
        assert note.user_id == "U05"


# ---------------------------------------------------------------- sweep
class TestSweep:
    def test_lapses_an_unrenewed_standard_rule_the_day_after_expiry(self) -> None:
        result = run_sweep([RULES["R04"]], PEOPLE, date(2026, 12, 31))
        [change] = result.changes
        assert (change.rule_id, change.after) == ("R04", "lapsed")
        assert change.rule.lapsed_on == date(2026, 12, 31)

    def test_does_not_lapse_a_rule_on_its_expiry_day(self) -> None:
        assert run_sweep([RULES["R04"]], PEOPLE, date(2026, 12, 30)).changes == []

    def test_escalates_a_critical_rule_instead_of_lapsing_it(self) -> None:
        result = run_sweep([RULES["R06"]], PEOPLE, DEMO_TARGET)
        [change] = result.changes
        assert change.after == "escalated"
        assert change.rule.lapsed_on is None
        assert {(n.user_id, n.kind) for n in result.notifications} == {("U07", "escalated")}

    def test_notifies_staff_who_reported_cost_when_a_rule_lapses(self) -> None:
        result = run_sweep([RULES["R04"]], PEOPLE, DEMO_TARGET, reporters={"R04": {"U01", "U05"}})
        kinds = {(n.user_id, n.kind) for n in result.notifications}
        assert ("U05", "lapsed") in kinds
        assert ("U01", "good_news") in kinds

    def test_the_sweep_is_idempotent(self) -> None:
        rules = list(RULES.values())
        first = run_sweep(rules, PEOPLE, DEMO_TARGET)
        after = apply_sweep(rules, first)
        keys = {n.dedupe_key for n in first.notifications if n.dedupe_key}
        second = run_sweep(after, PEOPLE, DEMO_TARGET, sent_keys=keys)
        assert second.changes == []
        assert second.notifications == []

    def test_demo_check_advancing_14_days_lapses_r01_and_r04_and_escalates_r06_only(self) -> None:
        rules = list(RULES.values())
        result = run_sweep(rules, PEOPLE, DEMO_TARGET)
        assert {(c.rule_id, c.after) for c in result.changes} == {
            ("R01", "lapsed"),
            ("R04", "lapsed"),
            ("R06", "escalated"),
        }
        after = {r.id: r for r in apply_sweep(rules, result)}
        unchanged = set(RULES) - {"R01", "R04", "R06"}
        assert all(after[i] == RULES[i] for i in unchanged)
        assert after["R01"].lapsed_on == date(2027, 1, 1)
        assert after["R04"].lapsed_on == date(2026, 12, 31)

    def test_demo_check_owners_are_notified_of_lapses_and_the_escalation(self) -> None:
        notes = {
            (n.user_id, n.rule_id, n.kind) for n in run_sweep(list(RULES.values()), PEOPLE, DEMO_TARGET).notifications
        }
        assert ("U05", "R04", "lapsed") in notes  # Arjun owns R04
        assert ("U07", "R01", "lapsed") in notes  # R01 is an orphan → Chief Actuary
        assert ("U07", "R06", "escalated") in notes


# ---------------------------------------------------------------- revival
class TestRevival:
    def test_a_lapsed_rule_can_be_restored_with_a_reason_and_gets_a_new_expiry(self) -> None:
        out = revive(
            RULES["R13"], LAKSHMI, LAKSHMI, "Regulator now requires wet signatures for SI above ₹50 Cr.", 3, SEED_TODAY
        )
        assert out.rule.status == "active"
        assert out.rule.lapsed_on is None
        assert out.rule.expiry_date == date(2027, 3, 18)
        assert out.event.event == "revived"
        assert display_status(out.rule, LAKSHMI, SEED_TODAY, last_event="revived") is DisplayStatus.RESTORED

    def test_restoring_without_a_reason_is_rejected(self) -> None:
        with pytest.raises(LifecycleError, match="reason"):
            revive(RULES["R13"], LAKSHMI, LAKSHMI, "  ", 3, SEED_TODAY)

    def test_only_lapsed_rules_can_be_restored(self) -> None:
        with pytest.raises(LifecycleError, match="Only lapsed"):
            revive(RULES["R03"], ARJUN, ARJUN, "A perfectly reasonable reason to restore.", 3, SEED_TODAY)

    def test_staff_can_request_a_revival_which_notifies_the_owner(self) -> None:
        event, note = request_revival(
            RULES["R13"], LAKSHMI, PRIYA, "Client in Block 9 insists on wet-signed forms.", SEED_TODAY
        )
        assert event.event == "revival_requested"
        assert (note.user_id, note.kind) == ("U06", "revival_requested")

    def test_staff_cannot_restore_a_rule_themselves(self) -> None:
        with pytest.raises(NotAllowedError):
            revive(RULES["R13"], LAKSHMI, PRIYA, "Client in Block 9 insists on wet-signed forms.", 3, SEED_TODAY)

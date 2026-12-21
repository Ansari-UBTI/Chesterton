"""Plain data types for the pure domain layer (no DB, no AI, no wall clock)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal

Tier = Literal["critical", "standard", "light"]
StoredStatus = Literal["active", "lapsed", "escalated", "retired"]

CHIEF_ACTUARY_ID = "U07"
SYSTEM_ACTOR = "system"


@dataclass(frozen=True)
class Person:
    id: str
    name: str
    role: str  # staff | owner | admin
    persona: str
    status: str = "active"  # active | left
    title: str = ""
    left_on: date | None = None
    is_seed: bool = False  # demo person: kept as history, never offered as a new owner

    @property
    def has_left(self) -> bool:
        return self.status == "left"

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def is_chief_actuary(self) -> bool:
        return self.persona == "chief_actuary" and not self.has_left


@dataclass(frozen=True)
class RuleState:
    id: str
    title: str
    tier: str
    rule_type: str
    effect_type: str
    effect_value: float | None
    scope: dict[str, Any]
    owner_user_id: str
    expiry_date: date
    review_period_months: int
    status: str
    created_on: date
    overlaps_glm_factor: str | None = None
    last_renewed_on: date | None = None
    lapsed_on: date | None = None
    description: str = ""
    original_reason: str = ""

    @property
    def is_critical(self) -> bool:
        return self.tier == "critical"


@dataclass(frozen=True)
class HistoryEvent:
    rule_id: str
    event: str
    actor_id: str
    event_date: date
    details: str


@dataclass(frozen=True)
class NotificationDraft:
    user_id: str
    rule_id: str | None
    kind: str
    message: str
    created_on: date
    dedupe_key: str | None = None


@dataclass(frozen=True)
class Building:
    id: str
    name: str
    building_type: str
    floors: int
    year_built: int
    flood_zone: str
    has_sprinklers: bool
    ev_chargers: int
    fire_noc_valid_till: date
    sprinkler_last_tested: date | None = None


@dataclass(frozen=True)
class Tenant:
    id: str
    company_name: str
    building_id: str
    occupancy_type: str
    declared_sum_insured: int
    has_server_room: bool = False
    has_gas_suppression: bool = False
    uses_lpg: bool = False
    floor_from: int = 1
    floor_to: int = 1


@dataclass(frozen=True)
class CostReportFact:
    rule_id: str
    report_date: date
    hours_lost: float
    deal_value_lost: float = 0.0
    reported_by: str = ""


@dataclass(frozen=True)
class QuoteImpact:
    """One rule's premium impact on one quote."""

    quote_id: str
    rule_id: str
    quote_date: date
    outcome: str  # won | lost | pending
    premium_impact: float
    final_premium: float = 0.0


@dataclass(frozen=True)
class ClaimFact:
    id: str
    cause: str
    loss_date: date
    amount: float
    building_id: str = ""


@dataclass
class SweepResult:
    changes: list[RuleChange] = field(default_factory=list)
    events: list[HistoryEvent] = field(default_factory=list)
    notifications: list[NotificationDraft] = field(default_factory=list)


@dataclass(frozen=True)
class RuleChange:
    rule_id: str
    before: str
    after: str  # lapsed | escalated
    rule: RuleState

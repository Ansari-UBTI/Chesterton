"""Typed copy of the seed rows the domain tests need (keep in sync with db/chesterton_neon.sql)."""

from __future__ import annotations

from datetime import date
from typing import Any

from app.domain.pricing import GlmTable
from app.domain.types import Building, ClaimFact, CostReportFact, Person, RuleState, Tenant

SEED_TODAY = date(2026, 12, 18)
DEMO_TARGET = date(2027, 1, 1)

PEOPLE: dict[str, Person] = {
    p.id: p
    for p in [
        Person("U01", "Priya Raman", "staff", "underwriter", title="Underwriter, Commercial Fire"),
        Person("U02", "Farhan Sheikh", "staff", "underwriter", title="Underwriter, Commercial Fire"),
        Person("U03", "Karthik Iyer", "staff", "pricing_analyst", title="Pricing Analyst"),
        Person("U04", "Suresh Babu", "staff", "risk_surveyor", title="Risk Surveyor"),
        Person("U05", "Arjun Menon", "owner", "pricing_actuary", title="Pricing Actuary"),
        Person("U06", "Lakshmi Narayanan", "owner", "head_of_underwriting", title="Head of Underwriting"),
        Person("U07", "Meena Krishnan", "owner", "chief_actuary", title="Chief Actuary"),
        Person("U08", "Vikram Sethi", "owner", "pricing_actuary", "left", "Former Pricing Actuary", date(2024, 9, 30)),
        Person("U09", "Ramesh Pillai", "owner", "head_of_underwriting", "left", "Former Head of UW", date(2022, 3, 31)),
        Person("U10", "Anand Prakash", "admin", "platform_admin", title="Platform Admin"),
    ]
}


def _rule(
    id: str,
    title: str,
    rule_type: str,
    tier: str,
    effect_type: str,
    effect_value: float | None,
    scope: dict[str, Any],
    overlaps: str | None,
    owner: str,
    created: date,
    renewed: date | None,
    expiry: date,
    review: int,
    status: str = "active",
    lapsed_on: date | None = None,
) -> RuleState:
    return RuleState(
        id=id,
        title=title,
        tier=tier,
        rule_type=rule_type,
        effect_type=effect_type,
        effect_value=effect_value,
        scope=scope,
        owner_user_id=owner,
        expiry_date=expiry,
        review_period_months=review,
        status=status,
        created_on=created,
        overlaps_glm_factor=overlaps,
        last_renewed_on=renewed,
        lapsed_on=lapsed_on,
    )


RULES: dict[str, RuleState] = {
    r.id: r
    for r in [
        _rule(
            "R01",
            "+25% flood loading on all DLF Porur risks",
            "loading",
            "standard",
            "multiplier",
            1.25,
            {"campus": "all"},
            "flood_zone",
            "U08",
            date(2021, 12, 6),
            None,
            date(2026, 12, 31),
            6,
        ),
        _rule(
            "R02",
            "+40% loading for tenants with a server room",
            "loading",
            "standard",
            "multiplier",
            1.40,
            {"has_server_room": True},
            "occupancy",
            "U05",
            date(2022, 8, 19),
            None,
            date(2027, 1, 15),
            6,
        ),
        _rule(
            "R03",
            "+30% loading for Hub food court kitchens using LPG",
            "loading",
            "standard",
            "multiplier",
            1.30,
            {"occupancy": "food_court", "uses_lpg": True},
            None,
            "U05",
            date(2020, 3, 2),
            None,
            date(2027, 1, 10),
            12,
        ),
        _rule(
            "R04",
            "Sprinkler credit capped at 10%",
            "discount_cap",
            "light",
            "discount_cap",
            0.90,
            {"has_sprinklers": True},
            "sprinklers",
            "U05",
            date(2021, 5, 10),
            None,
            date(2026, 12, 30),
            3,
        ),
        _rule(
            "R05",
            "Physical survey before every policy",
            "process",
            "light",
            "process",
            None,
            {"campus": "all"},
            None,
            "U06",
            date(2019, 6, 14),
            None,
            date(2027, 2, 28),
            3,
        ),
        _rule(
            "R06",
            "Exclude claims above ₹10 crore from model data",
            "data",
            "critical",
            "data",
            100_000_000,
            {"model": "glm_v4.2"},
            None,
            "U07",
            date(2020, 1, 20),
            None,
            date(2026, 12, 31),
            12,
        ),
        _rule(
            "R07",
            "Renewal premium change capped at ±15%",
            "capping",
            "standard",
            "cap_change",
            0.15,
            {"transaction": "renewal"},
            None,
            "U05",
            date(2022, 11, 2),
            date(2026, 9, 10),
            date(2027, 9, 30),
            12,
        ),
        _rule(
            "R08",
            "Minimum premium ₹25,000 per policy",
            "minimum_premium",
            "light",
            "min_premium",
            25000,
            {"campus": "all"},
            None,
            "U06",
            date(2020, 9, 1),
            None,
            date(2027, 3, 31),
            3,
        ),
        _rule(
            "R09",
            "Referral for sum insured ₹100 crore and above",
            "referral",
            "standard",
            "referral",
            1_000_000_000,
            {"min_sum_insured": 1_000_000_000},
            None,
            "U06",
            date(2021, 2, 15),
            None,
            date(2027, 1, 31),
            6,
        ),
        _rule(
            "R10",
            "Campus accumulation limit ₹600 crore",
            "accumulation",
            "critical",
            "accumulation",
            6_000_000_000,
            {"campus": "all"},
            None,
            "U07",
            date(2023, 4, 3),
            date(2026, 7, 1),
            date(2027, 6, 30),
            12,
        ),
        _rule(
            "R11",
            "Valid Fire NOC required before issue or renewal",
            "regulatory",
            "critical",
            "compliance",
            None,
            {"campus": "all"},
            None,
            "U07",
            date(2019, 3, 11),
            date(2026, 7, 1),
            date(2027, 12, 31),
            12,
        ),
        _rule(
            "R12",
            "+20% loading in blocks with basement EV charging",
            "loading",
            "standard",
            "multiplier",
            1.20,
            {"building_has_ev_chargers": True},
            None,
            "U05",
            date(2025, 8, 11),
            date(2026, 8, 20),
            date(2027, 2, 28),
            6,
        ),
        _rule(
            "R13",
            "Wet-signed hard-copy proposal forms",
            "process",
            "light",
            "process",
            None,
            {"campus": "all"},
            None,
            "U06",
            date(2018, 11, 20),
            None,
            date(2026, 10, 31),
            3,
            "lapsed",
            date(2026, 11, 1),
        ),
    ]
}


def _b(
    id: str,
    name: str,
    year: int,
    flood: str,
    ev: int,
    noc: date,
    kind: str = "office_block",
    floors: int = 10,
    tested: date | None = None,
) -> Building:
    return Building(id, name, kind, floors, year, flood, True, ev, noc, tested)


BUILDINGS: dict[str, Building] = {
    b.id: b
    for b in [
        _b("B01", "Block 1", 2008, "high", 0, date(2027, 6, 30)),
        _b("B02", "Block 2", 2008, "high", 0, date(2027, 3, 31)),
        _b("B03", "Block 3", 2009, "high", 0, date(2027, 1, 20), tested=date(2024, 11, 5)),
        _b("B04", "Block 4", 2010, "medium", 12, date(2027, 8, 31)),
        _b("B05", "Block 5", 2011, "medium", 8, date(2027, 5, 31)),
        _b("B06", "Block 6", 2012, "medium", 0, date(2027, 9, 30)),
        _b("B07", "Block 7", 2013, "medium", 0, date(2027, 4, 30)),
        _b("B08", "Block 8", 2014, "low", 10, date(2027, 10, 31)),
        _b("B09", "Block 9", 2015, "low", 0, date(2027, 7, 31)),
        _b("B10", "Block 10", 2016, "low", 0, date(2027, 11, 30)),
        _b("HUB", "The Hub", 2012, "medium", 6, date(2026, 12, 31), kind="mall", floors=4),
    ]
}

TENANTS: dict[str, Tenant] = {
    t.id: t
    for t in [
        Tenant("T003", "Ventura Byte", "B01", "it_office", 338_800_000),
        Tenant("T004", "Northwind Fintech", "B01", "it_office", 354_600_000, has_server_room=True),
        Tenant("T013", "Umbra Cloud Hosting", "B04", "server_room", 1_200_000_000, True, True),
        Tenant("T021", "Talon Data Centre Services", "B06", "server_room", 1_650_000_000, True, False),
        Tenant("T033", "Vayu Edge Compute", "B09", "server_room", 880_000_000, True, True),
        Tenant("T034", "Deccan DataWorks", "B09", "it_office", 462_100_000),
        Tenant("T038", "Saffron Cloud Services", "B10", "it_office", 649_000_000, True, True),
        Tenant("T041", "Spice Route Food Court", "HUB", "food_court", 35_900_000, uses_lpg=True),
        Tenant("T044", "Chettinad Kitchen Co", "HUB", "food_court", 10_000_000, uses_lpg=True),
        Tenant("T050", "Petal & Perfume", "HUB", "retail", 61_600_000),
    ]
}

GLM: GlmTable = {
    ("base_rate", "per_mille"): 0.40,
    ("occupancy", "it_office"): 1.00,
    ("occupancy", "server_room"): 1.35,
    ("occupancy", "food_court"): 1.40,
    ("occupancy", "retail"): 1.15,
    ("occupancy", "cinema"): 1.30,
    ("occupancy", "gym"): 1.05,
    ("occupancy", "bank_branch"): 1.00,
    ("occupancy", "entertainment"): 1.20,
    ("flood_zone", "low"): 1.00,
    ("flood_zone", "medium"): 1.10,
    ("flood_zone", "high"): 1.20,
    ("sprinklers", "yes"): 0.85,
    ("sprinklers", "no"): 1.00,
    ("building_age", "0-10"): 1.00,
    ("building_age", "11-15"): 1.04,
    ("building_age", "16+"): 1.08,
    ("sum_insured_band", "<10cr"): 1.10,
    ("sum_insured_band", "10-50cr"): 1.00,
    ("sum_insured_band", ">50cr"): 0.92,
    ("gas_suppression", "yes"): 0.90,
    ("gas_suppression", "no"): 1.00,
    ("claims_last_3y", "0"): 1.00,
    ("claims_last_3y", "1"): 1.10,
    ("claims_last_3y", "2+"): 1.25,
}

# Cost reports for R13 (seed C0142–C0150).
R13_REPORTS: list[CostReportFact] = [
    CostReportFact("R13", date(2026, 7, 14), 2, reported_by="U01"),
    CostReportFact("R13", date(2026, 7, 16), 1, reported_by="U01"),
    CostReportFact("R13", date(2026, 8, 13), 4, reported_by="U01"),
    CostReportFact("R13", date(2026, 8, 17), 5, reported_by="U01"),
    CostReportFact("R13", date(2026, 8, 17), 4, reported_by="U01"),
    CostReportFact("R13", date(2026, 8, 20), 1, reported_by="U02"),
    CostReportFact("R13", date(2026, 8, 24), 4, reported_by="U01"),
    CostReportFact("R13", date(2026, 8, 28), 1.5, reported_by="U01"),
    CostReportFact("R13", date(2026, 10, 13), 0.5, reported_by="U02"),
]

FLOOD_CLAIMS: list[ClaimFact] = [
    ClaimFact("CLM-0007", "flood", date(2021, 11, 26), 32_000_000, "B02"),
    ClaimFact("CLM-0063", "flood", date(2026, 2, 1), 653_113, "B04"),
    ClaimFact("CLM-0004", "flood", date(2026, 11, 7), 846_089, "B07"),
]

EV_CLAIMS: list[ClaimFact] = [ClaimFact("CLM-0071", "ev_fire", date(2025, 7, 24), 16_000_000, "B04")]

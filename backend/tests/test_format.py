from __future__ import annotations

from app.format import format_inr
from app.services.rules_view import best_matching_sentence


def test_format_inr_uses_indian_grouping_lakhs_and_crores() -> None:
    assert format_inr(25000) == "₹25,000"
    assert format_inr(125000, compact=False) == "₹1,25,000"
    assert format_inr(420000) == "₹4.2 L"
    assert format_inr(125_000_000) == "₹12.5 Cr"
    assert format_inr(-25000) == "−₹25,000"


def test_source_highlight_picks_the_sentence_that_matches_the_rule_reason() -> None:
    body = "Background. Basement flooding at Block 2 in November 2021 cost Rs 3.2 crore. We add 25% to every risk."
    assert best_matching_sentence(body, "One basement flood claim at Block 2 in November 2021") == (
        "Basement flooding at Block 2 in November 2021 cost Rs 3.2 crore."
    )
    assert best_matching_sentence("Nothing related here.", "Sprinkler declarations") is None

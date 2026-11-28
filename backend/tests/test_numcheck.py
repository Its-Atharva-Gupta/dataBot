"""The number-check on the AI summary: every figure in a bullet must match a calculated fact."""

import pytest

from app.analysis.facts import Fact
from app.summary.numcheck import check_bullet

FACTS = [
    Fact("kpi.latest", "Sales in Mar 2025", 41200.0, None, "41,200", "Sum of Sales in Mar 2025", "value", ["Mar 2025"]),
    Fact("kpi.change_pct", "Change in Sales, Mar 2025 vs Feb 2025", -12.3, "%", "−12.3%", "(41,200 − 46,980) ÷ 46,980", "change_pct", ["Mar 2025", "Feb 2025"]),
    Fact("kpi.change_abs", "Difference in Sales, Mar 2025 minus Feb 2025", -5780.0, None, "−5,780", "41,200 − 46,980", "change_abs", ["Mar 2025", "Feb 2025"]),
    Fact("kpi.total", "Total Sales", 1234567.0, None, "1,234,567", "Sum of Sales over 2,160 rows"),
    Fact("stacked-1.driver_abs", "Biggest change by Region: North, Mar 2025 vs Feb 2025", -4100.0, None, "−4,100", "…", "change_abs", ["North", "Mar 2025", "Feb 2025"]),
    Fact("bar-1.south.share", "Share of Sales from Region South", 31.4, "%", "31.4%", "…", "share", ["South"]),
    Fact("hist.median", "Median resolution hours", 4.5, None, "4.5", "…"),
    Fact("team.top", "Highest tickets by team: Tier 1", 812.0, None, "812", "…", "value", ["Tier 1"]),
    Fact("scatter.r", "Correlation between Units and Sales (r)", 0.873, None, "0.87", "…", "stat"),
]
NAMES = {"North", "South", "East", "West", "Tier 1", "Tier 2", "Other"}


def check(text, cited=()):
    return check_bullet(text, list(cited), FACTS, NAMES)


# --- passes -------------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "Sales dropped 12% in Mar 2025.",
    "Sales were 41,200 in March, down 12.3% on February.",
    "Total sales came to 1,234,567.",
    "Total sales came to about 1.2 million.",
    "Total sales came to $1.23M.",
    "South brought in 31.4% of sales.",
    "South brought in 31 percent of sales.",
    "The median ticket took 4.5 hours.",
    "Sales fell by 5,780 compared with February.",
    "Sales were −12.3% on February.",
    "Units and sales move together (r = 0.87).",
    "Tier 1 handled the most tickets, 812 in all.",
])
def test_correct_bullets_pass(text):
    c = check(text)
    assert c.ok, c.problems


def test_the_brief_example_passes_when_it_cites_the_north_figure():
    text = "Sales fell 12.3% in March, mostly in the North region."
    assert check(text, cited=["kpi.change_pct", "stacked-1.driver_abs"]).ok
    # without the North figure behind it, "mostly in the North" is an unchecked claim
    assert not check(text, cited=["kpi.change_pct"]).ok


def test_spans_mark_each_checked_figure():
    text = "Sales were 41,200 in March, down 12.3% on February."
    c = check(text)
    assert [text[s.start:s.end] for s in c.spans] == ["41,200", "12.3%"]
    assert [s.fact_id for s in c.spans] == ["kpi.latest", "kpi.change_pct"]


# --- failures -----------------------------------------------------------------------------

def test_wrong_percentage_fails():
    c = check("Sales fell 15% in March.")
    assert not c.ok and "“15%” doesn't match any calculated figure." in c.problems


def test_rounding_must_be_honest():
    assert not check("Sales fell 12.0% in March.").ok   # 12.3 written to one decimal is 12.3
    assert not check("Sales fell 13% in March.").ok     # 12.3 rounds to 12, not 13
    assert not check("Total sales came to 1.3 million.").ok


def test_invented_number_fails():
    c = check("Sales were 41,200 in March, and 7 regions grew.")
    assert not c.ok and any("“7”" in p for p in c.problems)


def test_wrong_direction_word_fails():
    c = check("Sales rose 12.3% in March.")
    assert not c.ok and any("went up" in p for p in c.problems)


def test_wrong_explicit_sign_fails():
    assert not check("Sales changed by +12.3% in March.").ok


def test_percent_only_matches_percentages():
    # 4.5 is a median in hours, not a percentage
    assert not check("Sales fell 4.5% in March.").ok


def test_wrong_name_fails():
    c = check("Sales fell 12.3% in March, mostly in the West region.", cited=["kpi.change_pct"])
    assert not c.ok and any("Mentions West" in p for p in c.problems)


def test_wrong_month_fails():
    c = check("Sales fell 12.3% in April.")
    assert not c.ok and any("April" in p for p in c.problems)


def test_wrong_year_fails():
    assert not check("Sales fell 12.3% in March 2024.").ok


def test_bare_year_must_be_covered():
    assert check("In 2025 sales fell 12.3% in March.").ok
    assert not check("Sales are the best since 2019, at 41,200 in March.").ok


def test_bullet_without_figures_fails():
    c = check("Sales are doing well overall.")
    assert not c.ok and c.problems == ["Has no figures to check."]


def test_numbers_inside_names_are_not_figures():
    # the "1" in "Tier 1" is part of a name, not a claim
    assert check("Tier 1 handled 812 tickets.").ok


def test_may_the_verb_is_not_a_month():
    assert check("Sales may have dipped: down 12.3% in March.").ok


def test_direction_is_read_per_clause():
    facts = FACTS + [Fact("riser", "Biggest rise by Channel: Online", 8.0, "%", "+8.0%", "…", "change_pct", ["Online", "Feb 2025"])]
    c = check_bullet("Sales fell 12.3% in March, while Online rose 8% on February.", [], facts, NAMES | {"Online"})
    assert c.ok, c.problems

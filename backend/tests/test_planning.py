"""The validator, the layout packer and the rules planner."""

from pathlib import Path

import pytest

from app.detect import convert, detect
from app.ingest import read_table
from app.planning import layout, rules_planner
from app.planning.spec import SIZE_COLS, Bar, KpiRow
from app.planning.validate import PlanContext, validate
from app.profile import build_profile

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def profile_of(name):
    t = read_table(name, (SAMPLES / name).read_bytes(), max_bytes=10 << 20, max_rows=50_000)
    cols = detect(t.df)
    return build_profile(convert(t.df, cols), cols)


@pytest.fixture(scope="module")
def retail():
    return PlanContext(profile_of("retail_sales.xlsx"))


@pytest.fixture(scope="module")
def tickets():
    return PlanContext(profile_of("support_tickets.csv"))


def spec(blocks, measure=None, **kw):
    return {"measure": measure or {"column": "Sales", "agg": "sum"}, "date": "Month", "blocks": blocks, **kw}


def types(s):
    return [b.type for b in s.blocks]


# --- layout ------------------------------------------------------------------------------

@pytest.mark.parametrize("sizes,rows", [
    (["full", "half", "half"], [[12], [6, 6]]),
    (["full", "half", "third"], [[12], [6, 6]]),            # third widens to fill the row
    (["two-thirds", "half"], [[12], [12]]),                 # half doesn't fit after 8: both rows widen
    (["third", "third", "third", "half"], [[4, 4, 4], [12]]),
    (["third", "half", "full"], [[4, 8], [12]]),
    (["half"], [[12]]),
])
def test_pack(sizes, rows):
    blocks = [Bar(category="x", size=s) for s in sizes]
    assert layout.pack(blocks) == rows


def test_pack_always_fills_rows_with_allowed_widths():
    import itertools
    names = list(SIZE_COLS)
    for combo in itertools.product(names, repeat=4):
        rows = layout.pack([Bar(category="x", size=s) for s in combo])
        assert all(sum(r) == 12 for r in rows)
        assert all(w in (4, 6, 8, 12) for r in rows for w in r)


# --- validator: structure ------------------------------------------------------------------

def test_kpi_row_is_added_and_first(retail):
    s = validate(spec([{"type": "bar", "category": "Region"}]), retail, planner="ai")
    assert types(s) == ["kpi_row", "bar"] and s.planner == "ai"


def test_trend_moves_right_after_kpis(retail):
    s = validate(spec([{"type": "bar", "category": "Region"}, {"type": "trend", "date": "Month"}, {"type": "kpi_row"}]), retail)
    assert types(s) == ["kpi_row", "trend", "bar"]


def test_second_kpi_row_dropped(retail):
    s = validate(spec([{"type": "kpi_row"}, {"type": "kpi_row", "kpis": ["count"]}]), retail)
    assert types(s) == ["kpi_row"] and any("second KPI row" in n for n in s.notes)


def test_unknown_block_types_and_garbage_are_dropped(retail):
    s = validate(spec([{"type": "pie3d", "category": "Region"}, "nonsense", {"type": "bar"}, {"type": "bar", "category": "Region"}]), retail)
    assert types(s) == ["kpi_row", "bar"]
    assert sum("not a valid block" in n for n in s.notes) == 3


def test_unknown_columns_are_dropped(retail):
    s = validate(spec([{"type": "bar", "category": "Customer"}, {"type": "histogram", "column": "Region"}]), retail)
    assert types(s) == ["kpi_row"]
    assert any("'Customer' is not a category" in n for n in s.notes)


def test_duplicates_dropped_and_block_cap(retail):
    many = [{"type": "bar", "category": "Region"}] * 2 + [{"type": "table", "rows": c} for c in ["Region", "Channel", "Category"]] * 4
    s = validate(spec(many), retail)
    assert types(s).count("bar") == 1
    assert len(s.blocks) - 1 <= 8


def test_ids_are_stable(retail):
    a = validate(spec([{"type": "bar", "category": "Region"}]), retail)
    b = validate(spec([{"type": "bar", "category": "Region", "size": "full", "question": "Other words?"}]), retail)
    assert a.blocks[1].id == b.blocks[1].id and a.blocks[1].id.startswith("bar-")


# --- validator: block rules ------------------------------------------------------------------

def test_donut_with_too_many_slices_becomes_bar(retail):
    s = validate(spec([{"type": "donut", "category": "Category"}]), retail)  # 6 categories
    assert types(s) == ["kpi_row", "bar"] and any("6 slices" in n for n in s.notes)


def test_donut_kept_for_few_slices(retail):
    assert types(validate(spec([{"type": "donut", "category": "Channel"}]), retail)) == ["kpi_row", "donut"]


def test_stacked_average_becomes_split_trend(tickets):
    raw = {"measure": {"column": "resolution_hours", "agg": "mean"}, "date": "created_at",
           "blocks": [{"type": "stacked", "x": "created_at", "series": "priority"}]}
    s = validate(raw, tickets)
    assert types(s) == ["kpi_row", "trend"] and s.blocks[1].split == "priority"


def test_summing_hours_is_corrected(tickets):
    s = validate({"measure": {"column": "resolution_hours", "agg": "sum"}, "blocks": []}, tickets)
    assert s.measure.agg == "mean" and any("adding it up means nothing" in n for n in s.notes)


def test_kpis_adapt_to_an_average(tickets):
    s = validate({"measure": {"column": "resolution_hours", "agg": "mean"}, "date": "created_at",
                  "blocks": [{"type": "kpi_row", "kpis": ["total", "average", "latest", "change"]}]}, tickets)
    assert s.blocks[0].kpis == ["count", "average", "latest", "change"]


def test_kpis_without_a_date(retail):
    raw = spec([{"type": "kpi_row", "kpis": ["latest", "change"]}])
    raw["date"] = None
    no_date = PlanContext({"rows": 5, "columns": [c for c in retail.profile["columns"] if c["type"] != "date"]})
    s = validate(raw, no_date)
    assert s.date is None and s.blocks[0].kpis == ["total", "average"]


def test_heatmap_hour_mode_needs_times(retail, tickets):
    s = validate(spec([{"type": "heatmap", "rows": "Month", "mode": "weekday_hour"}]), retail)
    assert s.blocks[1].mode == "weekday_week"
    t = validate({"measure": {"agg": "count"}, "blocks": [{"type": "heatmap", "rows": "created_at", "mode": "weekday_hour"}]}, tickets)
    assert t.blocks[1].mode == "weekday_hour"


def test_scatter_rules(retail):
    s = validate(spec([{"type": "scatter", "x": "Units", "y": "Sales", "color": "Category"}]), retail)  # 6 values: too many
    assert s.blocks[1].color is None
    assert types(validate(spec([{"type": "scatter", "x": "Units", "y": "Units"}]), retail)) == ["kpi_row"]


def test_block_measure_override(tickets):
    raw = {"measure": {"column": "resolution_hours", "agg": "mean"}, "date": "created_at",
           "blocks": [{"type": "bar", "category": "priority", "measure": {"agg": "count"}}]}
    s = validate(raw, tickets)
    assert s.blocks[1].measure.agg == "count" and s.blocks[1].measure.column is None


def test_bad_measure_falls_back(retail):
    s = validate(spec([], measure={"column": "Region", "agg": "sum"}), retail)
    assert s.measure.column == "Sales" and any("not a number column" in n for n in s.notes)


def test_filters_validated(retail):
    s = validate(spec([], filters=["Region", "Sales", "Nope", "Channel", "Category", "Region"]), retail)
    assert s.filters == ["Region", "Channel", "Category"]


# --- validator: titles ------------------------------------------------------------------------

def test_titles_with_digits_are_replaced(retail):
    s = validate(spec([{"type": "bar", "category": "Region", "question": "Which region made 40% of sales?"}]), retail)
    q = s.blocks[1].question
    assert not any(ch.isdigit() for ch in q) and q == "Which Region has the most Sales?"


def test_titles_are_cleaned_and_capped(retail):
    s = validate(spec([{"type": "bar", "category": "Region", "question": "<b>Who</b>   leads\nthe pack " + "very " * 30}]), retail)
    q = s.blocks[1].question
    assert "<" not in q and "\n" not in q and len(q) <= 70 and q.startswith("Who leads the pack")


def test_missing_titles_get_a_default(retail):
    s = validate(spec([{"type": "trend", "date": "Month"}]), retail)
    assert s.blocks[1].question == "How did Sales change over time?"


@pytest.mark.parametrize("raw, expected", [
    ("Sales Performance Dashboard", "Sales Performance"),
    ("Website Traffic Overview", "Website Traffic"),
    ("Support tickets: summary.", "Support tickets"),
    ("Retail sales", "Retail sales"),
    ("Dashboard", ""),
    ("Sales in 2025", ""),  # no unchecked figures, so the page falls back to the file name
    ("<i>Sales</i> report", "Sales"),
])
def test_dashboard_title_keeps_just_the_subject(raw, expected):
    from app.planning.validate import dashboard_title
    assert dashboard_title(raw) == expected


# --- rules planner ---------------------------------------------------------------------------

def test_rules_plan_retail():
    s = rules_planner.plan(profile_of("retail_sales.xlsx"))
    assert s.planner == "rules" and s.measure.column == "Sales" and s.measure.agg == "sum" and s.date == "Month"
    assert types(s) == ["kpi_row", "trend", "bar", "stacked", "performers"]
    assert s.filters and all(f in ("Region", "Channel", "Category") for f in s.filters)
    assert s.notes == []  # the rules planner's own plan needs no fixing


def test_rules_plan_traffic():
    s = rules_planner.plan(profile_of("website_traffic.csv"))
    assert s.measure.column == "sessions" and s.date == "date"
    assert types(s)[:2] == ["kpi_row", "trend"] and "bar" in types(s)


def test_rules_plan_tickets_uses_an_average():
    s = rules_planner.plan(profile_of("support_tickets.csv"))
    assert s.measure.column == "resolution_hours" and s.measure.agg == "mean"
    assert "stacked" not in types(s)  # averages can't be stacked
    assert s.blocks[0].kpis[0] != "total"


def test_rules_plan_without_dates_or_categories():
    p = {"rows": 10, "columns": [{"name": "score", "type": "number", "missing": 0, "distinct": 10}]}
    s = rules_planner.plan(p)
    assert types(s) == ["kpi_row", "histogram"] and s.date is None

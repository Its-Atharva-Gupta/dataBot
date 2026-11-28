"""Each block's maths on small hand-checked tables, plus a smoke run of every block on the samples."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.analysis.filters import Filters, build_context
from app.analysis.measures import Measure
from app.blocks import bar, drivers, heatmap, histogram, performers, scatter, stacked, table, trend
from app.blocks.catalogue import compute_block
from app.detect import convert, detect
from app.ingest import read_table
from app.planning import spec as S

SUM = Measure("sales", "sum")


def ctx_for(df, m=SUM, date_col=None, filters=None):
    return build_context(df, m, date_col, filters or Filters())


# 12 regions, one row each: R1 = 120, R2 = 110 ... R12 = 10. Total 780.
REGIONS = pd.DataFrame({
    "region": pd.Series([f"R{i}" for i in range(1, 13)], dtype="string"),
    "sales": [10.0 * (13 - i) for i in range(1, 13)],
})


# --- bar / donut ---------------------------------------------------------------------------

def test_bar_top_ten_plus_other():
    d = bar.compute(ctx_for(REGIONS), "region")
    assert [i["name"] for i in d["items"]] == [f"R{i}" for i in range(1, 11)]
    assert d["other"]["value"] == 30 and d["other"]["count"] == 2  # R11 20 + R12 10
    assert d["total"] == 780 and d["categories"] == 12
    assert d["items"][0]["share"] == pytest.approx(120 / 780 * 100)
    assert sum(i["share"] for i in d["items"]) + d["other"]["share"] == pytest.approx(100)


def test_bar_other_average_is_computed_from_its_rows():
    df = pd.DataFrame({"g": pd.Series(["a", "a", "b", "c", "c", "c"], dtype="string"), "sales": [10.0, 30, 50, 1, 2, 3]})
    d = bar.compute(ctx_for(df, Measure("sales", "mean")), "g", top=3)
    assert [(i["name"], i["value"]) for i in d["items"]] == [("b", 50), ("a", 20), ("c", 2)]
    assert "share" not in d["items"][0]  # shares of an average mean nothing
    df2 = pd.concat([df, pd.DataFrame({"g": pd.Series(["d", "e"], dtype="string"), "sales": [100.0, 0.0]})])
    d2 = bar.compute(ctx_for(df2, Measure("sales", "mean")), "g", top=3)
    # top 3 by average: d 100, b 50, a 20. Other = rows of c and e: (1 + 2 + 3 + 0) / 4 = 1.5
    assert d2["other"]["value"] == pytest.approx(1.5)


def test_donut_folds_to_five_plus_other():
    d = bar.compute_donut(ctx_for(REGIONS), "region")
    assert len(d["items"]) == 6 and d["items"][-1]["name"] == "Other"
    assert d["items"][-1]["value"] == sum(10.0 * (13 - i) for i in range(6, 13))


# --- histogram -----------------------------------------------------------------------------

def test_histogram_discrete_ratings():
    df = pd.DataFrame({"rating": [1.0, 2, 2, 3, 5, 5, 5]})
    d = histogram.compute(ctx_for(df), "rating")
    assert d["discrete"] and [b["label"] for b in d["bins"]] == ["1", "2", "3", "4", "5"]
    assert [b["count"] for b in d["bins"]] == [1, 2, 1, 0, 3]


def test_histogram_continuous_bins():
    rng = np.random.default_rng(1)
    df = pd.DataFrame({"hours": rng.gamma(2, 10, 1000).round(2)})
    d = histogram.compute(ctx_for(df), "hours")
    assert not d["discrete"] and 8 <= len(d["bins"]) <= 31
    assert sum(b["count"] for b in d["bins"]) == 1000
    assert d["bins"][0]["from"] <= d["stats"]["min"] and d["bins"][-1]["to"] >= d["stats"]["max"]
    widths = {round(b["to"] - b["from"], 6) for b in d["bins"]}
    assert len(widths) == 1  # equal, rounded widths


def test_histogram_single_value():
    d = histogram.compute(ctx_for(pd.DataFrame({"x": [4.5, 4.5]})), "x")
    assert len(d["bins"]) == 1 and d["bins"][0]["count"] == 2


# --- stacked / trend -----------------------------------------------------------------------

MONTHLY = pd.DataFrame({
    "month": pd.to_datetime(["2025-01-01", "2025-01-01", "2025-02-01", "2025-02-01", "2025-03-01", "2025-03-01"]),
    "channel": pd.Series(["Store", "Online"] * 3, dtype="string"),
    "region": pd.Series(["N", "S", "N", "S", "N", "S"], dtype="string"),
    "sales": [100.0, 50, 120, 60, 90, 80],
})


def test_stacked_over_time():
    d = stacked.compute(ctx_for(MONTHLY, date_col="month"), "month", "channel", x_is_date=True)
    assert d["x_kind"] == "date" and d["x"] == ["Jan 25", "Feb 25", "Mar 25"]
    by = {s["name"]: s["values"] for s in d["series"]}
    assert by == {"Store": [100, 120, 90], "Online": [50, 60, 80]}
    assert d["totals"] == [150, 180, 170]


def test_stacked_category_within_category():
    d = stacked.compute(ctx_for(MONTHLY), "region", "channel", x_is_date=False)
    assert d["x"] == ["N", "S"]  # N 310, S 190
    by = {s["name"]: s["values"] for s in d["series"]}
    assert by["Store"] == [310, 0] and by["Online"] == [0, 190]


def test_trend_with_split():
    d = trend.compute(ctx_for(MONTHLY, date_col="month"), split="channel")
    assert [p["value"] for p in d["points"]] == [150, 180, 170]
    assert [p["label"] for p in d["points"]] == ["Jan 2025", "Feb 2025", "Mar 2025"]
    assert {s["name"]: s["values"] for s in d["series"]} == {"Store": [100, 120, 90], "Online": [50, 60, 80]}


def test_trend_split_folds_into_other():
    rows = [(f"2025-0{m}-01", f"C{c}", float(c)) for m in (1, 2) for c in range(1, 8)]
    df = pd.DataFrame(rows, columns=["month", "c", "sales"]).astype({"c": "string"})
    df["month"] = pd.to_datetime(df["month"])
    d = trend.compute(ctx_for(df, date_col="month"), split="c")
    names = [s["name"] for s in d["series"]]
    assert names == ["C7", "C6", "C5", "C4", "C3", "Other"]
    assert d["series"][-1]["values"] == [3.0, 3.0]  # C1 + C2


def test_trend_empty_selection():
    d = trend.compute(ctx_for(MONTHLY, date_col="month", filters=Filters(categories={"region": ["X"]})))
    assert d == {"empty": True}


# --- heatmap / scatter -----------------------------------------------------------------------

def test_heatmap_categories():
    d = heatmap.compute(ctx_for(MONTHLY), "region", "channel", "categories")
    cell = {(d["y"][y], d["x"][x]): v for x, y, v in d["cells"]}
    assert cell[("N", "Store")] == 310 and cell[("S", "Online")] == 190
    assert d["min"] == 190 and d["max"] == 310


def test_heatmap_weekday_hour():
    df = pd.DataFrame({"t": pd.to_datetime(["2025-11-24 09:15", "2025-11-24 09:45", "2025-11-30 18:00"]), "sales": [1.0, 2, 5]})
    d = heatmap.compute(ctx_for(df, Measure(None, "count"), date_col="t"), "t", None, "weekday_hour")
    cell = {(d["y"][y], d["x"][x]): v for x, y, v in d["cells"]}
    assert cell[("Mon", "09")] == 2 and cell[("Sun", "18")] == 1


def test_scatter_correlation_and_sampling():
    x = np.arange(3000, dtype=float)
    df = pd.DataFrame({"a": x, "b": 2 * x + 1})
    d = scatter.compute(ctx_for(df), "a", "b")
    assert d["total"] == 3000 and d["shown"] == 2000
    assert d["r"] == pytest.approx(1.0)


# --- drivers (what moved the KPI change) ------------------------------------------------------

# Jan: A 100, B 50, C 20. Feb: A 60, B 70, C has no rows. Channel splits each region's rows.
MOVES = pd.DataFrame({
    "month": pd.to_datetime(["2025-01-01"] * 4 + ["2025-02-01"] * 3),
    "region": pd.Series(["A", "A", "B", "C", "A", "B", "B"], dtype="string"),
    "channel": pd.Series(["x", "y", "x", "y", "x", "x", "y"], dtype="string"),
    "sales": [70.0, 30, 50, 20, 60, 40, 30],
})


def test_drivers_pick_the_largest_move_per_column():
    d = drivers.compute(ctx_for(MOVES, date_col="month"), ["region", "channel"])
    region = next(x for x in d if x["column"] == "region")
    # A −40, B +20, C −20 (no rows in Feb is a real zero for a sum): A moved most
    assert (region["name"], region["diff"], region["latest"], region["previous"]) == ("A", -40, 60, 100)
    assert region["pct"] == pytest.approx(-40.0)
    assert (region["latest_label"], region["previous_label"]) == ("Feb 2025", "Jan 2025")
    channel = next(x for x in d if x["column"] == "channel")
    # x: Jan 120, Feb 100 (−20). y: Jan 50, Feb 30 (−20). A tie keeps the first.
    assert channel["diff"] == -20
    assert [x["column"] for x in d] == ["region", "channel"]  # largest move first


def test_drivers_for_averages_skip_values_missing_from_a_period():
    d = drivers.compute(ctx_for(MOVES, Measure("sales", "mean"), date_col="month"), ["region"])
    # A: 50 -> 60 (+10), B: 50 -> 35 (−15), C only in Jan, so it has no change to report
    assert (d[0]["name"], d[0]["diff"]) == ("B", -15)


def test_drivers_need_two_values_and_a_previous_period():
    one_region = ctx_for(MOVES, date_col="month", filters=Filters(categories={"region": ["A"]}))
    assert drivers.compute(one_region, ["region"]) == []
    assert [x["column"] for x in drivers.compute(one_region, ["region", "channel"])] == ["channel"]
    jan_only = MOVES[MOVES["month"] == "2025-01-01"]
    assert drivers.compute(ctx_for(jan_only, date_col="month"), ["region"]) == []
    assert drivers.compute(ctx_for(MOVES), ["region"]) == []  # no date column
    assert drivers.compute(ctx_for(MOVES, date_col="month"), ["month", "missing"]) == []


def test_kpi_row_carries_drivers_only_with_a_change():
    m = S.MeasureSpec(column="sales", agg="sum")
    with_change = compute_block(S.KpiRow(kpis=["total", "change"]), MOVES, m, "month", Filters(), {}, driver_columns=["region"])
    assert with_change["drivers"][0]["name"] == "A"
    without = compute_block(S.KpiRow(kpis=["total", "average"]), MOVES, m, "month", Filters(), {}, driver_columns=["region"])
    assert "drivers" not in without


# --- performers / table ----------------------------------------------------------------------

def test_performers_top_and_bottom_do_not_overlap():
    d = performers.compute(ctx_for(REGIONS), "region")
    assert [r["name"] for r in d["top"]] == ["R1", "R2", "R3", "R4", "R5"]
    assert [r["name"] for r in d["bottom"]] == ["R12", "R11", "R10", "R9", "R8"]
    assert d["bottom"][0]["rank"] == 12 and d["count"] == 12


def test_performers_few_categories_split_into_top_and_bottom():
    d = performers.compute(ctx_for(REGIONS.head(7)), "region")
    assert [r["name"] for r in d["top"]] == ["R1", "R2", "R3", "R4"] and [r["name"] for r in d["bottom"]] == ["R7", "R6", "R5"]
    five = performers.compute(ctx_for(REGIONS.head(5)), "region")
    assert len(five["top"]) == 3 and len(five["bottom"]) == 2


def test_performers_change_vs_previous_period():
    d = performers.compute(ctx_for(MONTHLY, date_col="month"), "channel", n=1)
    store = d["top"][0]
    assert store["name"] == "Store" and store["change_pct"] == pytest.approx(-25.0)  # Mar 90 vs Feb 120
    assert d["change_label"] == "vs Feb 2025"
    assert d["bottom"][0]["change_pct"] == pytest.approx(80 / 60 * 100 - 100)


def test_table_pivot():
    d = table.compute(ctx_for(MONTHLY), "region", "channel")
    assert d["columns"] == ["region", "Store", "Online", "All channel"]
    assert d["rows"][0][0] == "N" and d["rows"][0][-1] == 310


# --- all blocks on the real samples ----------------------------------------------------------

def sample(name):
    t = read_table(name, (Path(__file__).resolve().parents[1] / "samples" / name).read_bytes(), max_bytes=10 << 20, max_rows=50_000)
    cols = detect(t.df)
    return convert(t.df, cols), {c.name: (c.number_format.unit if c.number_format else None) for c in cols}


@pytest.mark.parametrize("block", [
    S.KpiRow(), S.Trend(date="Month", split="Region"), S.Bar(category="Category"), S.Stacked(x="Month", series="Channel"),
    S.Stacked(x="Region", series="Category"), S.Histogram(column="Units"), S.Donut(category="Channel"),
    S.Heatmap(rows="Region", cols="Category"), S.Heatmap(rows="Month", mode="weekday_week"),
    S.Scatter(x="Units", y="Sales", color="Channel"), S.Performers(category="Region"), S.Table(rows="Region", cols="Channel"),
    S.Table(rows="Category"),
])
def test_every_block_on_retail(block):
    typed, units = sample("retail_sales.xlsx")
    data = compute_block(block, typed, S.MeasureSpec(column="Sales", agg="sum"), "Month", Filters(), units)
    assert "empty" not in data and data["row_count"] == 2160
    import json
    json.dumps(data)  # everything the API returns must be JSON


def test_blocks_on_tickets_with_an_average_measure():
    typed, units = sample("support_tickets.csv")
    m = S.MeasureSpec(column="resolution_hours", agg="mean")
    for block in [S.KpiRow(kpis=["average", "latest", "change"]), S.Trend(date="created_at", split="priority"),
                  S.Bar(category="category"), S.Histogram(column="resolution_hours"),
                  S.Heatmap(rows="created_at", mode="weekday_hour"),
                  S.Bar(category="priority", measure=S.MeasureSpec(agg="count"))]:
        data = compute_block(block, typed, m, "created_at", Filters(), units)
        assert "empty" not in data
    counts = compute_block(S.Bar(category="priority", measure=S.MeasureSpec(agg="count")), typed, m, "created_at", Filters(), units)
    assert counts["total"] == len(typed)


def test_table_rows_are_not_overwritten_by_the_row_count():
    typed, units = sample("retail_sales.xlsx")
    data = compute_block(S.Table(rows="Region"), typed, S.MeasureSpec(column="Sales", agg="sum"), "Month", Filters(), units)
    assert isinstance(data["rows"], list) and len(data["rows"]) == 5 and data["row_count"] == 2160

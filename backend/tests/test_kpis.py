"""Periods, filters, KPI maths and period-over-period change, on small hand-checked tables."""

from datetime import date

import pandas as pd
import pytest

from app.analysis import periods
from app.analysis.filters import Filters, build_context
from app.analysis.format import fmt, fmt_pct, fmt_signed
from app.analysis.measures import Measure
from app.blocks import kpi
from app.blocks.kpi import KpiError

SUM = Measure("sales", "sum")


def frame(rows) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=["when", "region", "sales"])
    df["when"] = pd.to_datetime(df["when"])
    df["region"] = df["region"].astype("string")
    df["sales"] = df["sales"].astype(float)
    return df


# Jan = 100 + 200 = 300, Feb = 150, Mar = 270 + 30 = 300. Total 750, 5 rows.
BASIC = frame([
    ("2025-01-05", "North", 100), ("2025-01-20", "South", 200),
    ("2025-02-10", "North", 150),
    ("2025-03-03", "North", 270), ("2025-03-28", "South", 30),
])


def kpis(df, kinds, measure=SUM, filters=None, granularity=None):
    ctx = build_context(df, measure, "when", filters or Filters(), granularity)
    return {k["kind"]: k for k in kpi.compute(ctx, kinds)}


# --- formatting --------------------------------------------------------------------------

@pytest.mark.parametrize("x,unit,out", [
    (1234567, None, "1,234,567"), (1234567.89, None, "1,234,568"), (45.6, None, "45.6"), (45.0, None, "45"),
    (3.256, None, "3.26"), (-12.0, None, "−12"), (1200, "$", "$1,200"), (43.94, "%", "43.9%"), (None, None, "n/a"),
    (0.004, None, "0"),
])
def test_fmt(x, unit, out):
    assert fmt(x, unit) == out


def test_fmt_pct_and_signed():
    assert fmt_pct(-10.66) == "−10.7%"
    assert fmt_pct(12.34, signed=True) == "+12.3%"
    assert fmt_signed(-20197) == "−20,197"
    assert fmt_signed(608) == "+608"


# --- periods -------------------------------------------------------------------------------

def test_bucket_week_starts_monday():
    s = pd.Series(pd.to_datetime(["2025-11-26", "2025-11-30", "2025-12-01"]))  # Wed, Sun, Mon
    assert periods.bucket(s, "week").dt.strftime("%Y-%m-%d").tolist() == ["2025-11-24", "2025-11-24", "2025-12-01"]


def test_bucket_month_quarter_year():
    s = pd.Series(pd.to_datetime(["2025-05-17"]))
    assert periods.bucket(s, "month")[0] == pd.Timestamp("2025-05-01")
    assert periods.bucket(s, "quarter")[0] == pd.Timestamp("2025-04-01")
    assert periods.bucket(s, "year")[0] == pd.Timestamp("2025-01-01")


@pytest.mark.parametrize("start,end,freq,expected", [
    ("2025-06-01", "2025-11-30", "D", "week"),     # 183 days: 27 weeks
    ("2025-06-01", "2025-06-30", "D", "day"),      # 30 days
    ("2024-01-01", "2025-12-01", "MS", "month"),   # 24 months
    ("2022-01-01", "2024-12-31", "D", "month"),    # 3 years of days: 157 weeks is too many
    ("2000-01-01", "2024-12-01", "MS", "year"),    # 300 months, 100 quarters: both over 60
])
def test_choose_granularity(start, end, freq, expected):
    assert periods.choose_granularity(pd.Series(pd.date_range(start, end, freq=freq))) == expected


def test_override_cannot_be_finer_than_the_data():
    monthly = pd.Series(pd.date_range("2024-01-01", "2025-12-01", freq="MS"))
    assert periods.choose_granularity(monthly, override="day") == "month"
    assert periods.choose_granularity(monthly, override="quarter") == "quarter"


def test_labels():
    t = pd.Timestamp("2025-03-10")
    assert periods.label(t, "month") == "Mar 2025"
    assert periods.label(t, "week") == "Week of 10 Mar 2025"
    assert periods.label(pd.Timestamp("2025-04-01"), "quarter") == "Q2 2025"


def test_partial_periods():
    first, mid_month = pd.Timestamp("2025-02-01"), pd.Timestamp("2025-03-14")
    assert periods.is_partial(pd.Timestamp("2025-03-01"), "month", first, mid_month, native="day")
    assert not periods.is_partial(pd.Timestamp("2025-02-01"), "month", first, mid_month, native="day")
    # monthly data dated the 1st is complete, not a "partial month"
    assert not periods.is_partial(pd.Timestamp("2025-12-01"), "month", first, pd.Timestamp("2025-12-01"), native="month")
    # daily data ending on a Sunday completes its week
    assert not periods.is_partial(pd.Timestamp("2025-11-24"), "week", first, pd.Timestamp("2025-11-30"), native="day")


# --- period-over-period change ---------------------------------------------------------------

def test_change_up_and_down():
    up = periods.change(110, 100)
    assert up.pct == pytest.approx(10.0) and up.abs == 10 and up.direction == "up"
    down = periods.change(88, 100)
    assert down.pct == pytest.approx(-12.0) and down.direction == "down"
    assert periods.change(100, 100).direction == "flat"


def test_change_previous_zero_gives_no_percentage():
    ch = periods.change(50, 0)
    assert ch.pct is None and ch.reason == "previous_zero" and ch.abs == 50


def test_change_previous_missing():
    ch = periods.change(50, None)
    assert ch.pct is None and ch.abs is None and ch.reason == "no_previous"


def test_change_from_a_negative_base():
    # -50 -> -25 is an improvement: +25 on a base of 50, so +50%
    ch = periods.change(-25, -50)
    assert ch.abs == 25 and ch.pct == pytest.approx(50.0)


# --- KPI maths -------------------------------------------------------------------------------

def test_basic_kpis():
    k = kpis(BASIC, ["total", "average", "latest", "change", "count", "max", "min"])
    assert k["total"]["value"] == 750 and k["total"]["display"] == "750"
    assert k["average"]["value"] == 150
    assert k["latest"]["value"] == 300 and k["latest"]["label"] == "Mar 2025" and not k["latest"]["partial"]
    assert k["change"]["value"] == pytest.approx(100.0)
    assert k["change"]["change"]["abs"] == 150 and k["change"]["label"] == "vs Feb 2025"
    assert k["change"]["display"] == "+100.0%"
    assert k["count"]["value"] == 5 and k["max"]["value"] == 270 and k["min"]["value"] == 30


def test_formulas_spell_out_the_arithmetic():
    k = kpis(BASIC, ["total", "change"])
    assert k["total"]["formula"] == "Sum of sales over 5 rows"
    assert k["change"]["formula"] == "(300 − 150) ÷ 150, Mar 2025 vs Feb 2025"


def test_category_filter_narrows_everything():
    k = kpis(BASIC, ["total", "latest", "change"], filters=Filters(categories={"region": ["North"]}))
    assert k["total"]["value"] == 520      # 100 + 150 + 270
    assert k["latest"]["value"] == 270
    assert k["change"]["value"] == pytest.approx(80.0)  # 270 vs 150


def test_date_filter_still_compares_with_the_period_before():
    k = kpis(BASIC, ["total", "change"], filters=Filters(date_from=date(2025, 3, 1), date_to=date(2025, 3, 31)))
    assert k["total"]["value"] == 300
    assert k["change"]["value"] == pytest.approx(100.0)  # March vs February, though February is outside the range


def test_reversed_date_range_is_swapped():
    k = kpis(BASIC, ["total"], filters=Filters(date_from=date(2025, 2, 28), date_to=date(2025, 2, 1)))
    assert k["total"]["value"] == 150


def test_first_period_has_no_previous():
    k = kpis(BASIC, ["change"], filters=Filters(date_to=date(2025, 1, 31)))
    assert k["change"]["value"] is None and k["change"]["change"]["reason"] == "no_previous"
    assert k["change"]["display"] == "n/a" and "No data for Dec 2024" in k["change"]["note"]


def test_month_with_no_rows_counts_as_zero_for_sums():
    gap = frame([("2025-01-10", "North", 100), ("2025-01-25", "North", 50), ("2025-03-10", "North", 80), ("2025-03-25", "North", 20)])
    k = kpis(gap, ["change"])
    assert k["change"]["change"]["reason"] == "previous_zero"  # February had no rows: 0, so no percentage
    assert k["change"]["note"] == "Feb 2025 was 0"


def test_month_with_no_rows_is_unknown_for_averages():
    gap = frame([("2025-01-10", "North", 100), ("2025-01-25", "North", 50), ("2025-03-10", "North", 80), ("2025-03-25", "North", 20)])
    k = kpis(gap, ["latest", "change"], measure=Measure("sales", "mean"))
    assert k["latest"]["value"] == 50
    assert k["change"]["change"]["reason"] == "no_previous"


def test_averaged_measure_has_no_total():
    with pytest.raises(KpiError):
        kpis(BASIC, ["total"], measure=Measure("sales", "mean"))


def test_count_measure():
    k = kpis(BASIC, ["total", "latest", "change"], measure=Measure(None, "count"))
    assert k["total"]["value"] == 5 and k["total"]["label"] == "Rows"
    assert k["latest"]["value"] == 2 and k["change"]["value"] == pytest.approx(100.0)  # 2 rows vs 1


def test_partial_latest_period_is_labelled():
    days = pd.date_range("2025-02-01", "2025-03-14", freq="D")
    df = frame([(d.strftime("%Y-%m-%d"), "North", 10) for d in days])
    k = kpis(df, ["latest", "change"], granularity="month")
    assert k["latest"]["partial"] and k["latest"]["note"] == "Latest month · partial month"
    assert k["latest"]["value"] == 140 and k["change"]["change"]["previous"] == 280
    assert "partial month" in k["change"]["note"]


def test_needs_a_date():
    ctx = build_context(BASIC.drop(columns="when"), SUM, None, Filters())
    with pytest.raises(KpiError):
        kpi.compute(ctx, ["latest"])
    assert kpi.compute(ctx, ["total"])[0]["value"] == 750


def test_empty_selection():
    k = kpis(BASIC, ["total", "average", "latest"], filters=Filters(categories={"region": ["West"]}))
    assert k["total"]["value"] is None and k["total"]["display"] == "n/a"
    assert k["latest"]["note"] == "No dated rows in this selection"


def test_trend_series_fills_gaps():
    gap = frame([("2025-01-10", "North", 100), ("2025-01-25", "North", 50), ("2025-03-10", "North", 80), ("2025-03-25", "North", 20)])
    ctx = build_context(gap, SUM, "when", Filters())
    s = ctx.period_values()
    assert s.index.strftime("%Y-%m").tolist() == ["2025-01", "2025-02", "2025-03"]
    assert s.tolist() == [150, 0, 100]

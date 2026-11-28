"""Column type detection, conversion, overrides and the profile sent to the planner."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.detect import apply_overrides, better_direction, convert, detect, detect_column, parse_numbers, suggest_aggregation
from app.ingest import read_table
from app.profile import build_profile

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def text(values) -> pd.Series:
    return pd.Series(values, dtype="string")


def kind(name, values) -> str:
    return detect_column(name, text(values) if all(isinstance(v, str) or v is None for v in values) else pd.Series(values)).type


# --- dates -------------------------------------------------------------------------------

@pytest.mark.parametrize("values", [
    ["2025-01-01", "2025-01-02", "2025-01-03"],
    ["2025-01-01 09:30", "2025-01-02 14:00", "2025-01-03 08:15"],
    ["31/01/2025", "28/02/2025", "15/03/2025"],
    ["01/31/2025", "02/28/2025", "03/15/2025"],
    ["Jan 2025", "Feb 2025", "Mar 2025"],
    ["2025-01", "2025-02", "2025-03"],
    ["15 Mar 2025", "16 Mar 2025", "17 Mar 2025"],
])
def test_date_formats(values):
    assert kind("when", values) == "date"


def test_native_excel_dates():
    assert kind("Month", pd.to_datetime(["2025-01-01", "2025-02-01"]).to_series().reset_index(drop=True)) == "date"


def test_day_first_ambiguity_is_noted():
    info = detect_column("d", text(["01/02/2025", "03/04/2025", "05/06/2025"]))
    assert info.type == "date" and info.date_format == "%d/%m/%Y"
    assert any("day/month" in n for n in info.notes)


def test_unambiguous_month_first():
    info = detect_column("d", text(["12/25/2025", "11/30/2025", "10/31/2025"]))
    assert info.date_format == "%m/%d/%Y" and not info.notes


def test_mostly_dates_with_a_few_bad_values():
    values = [f"2025-01-{d:02d}" for d in range(1, 29)] + ["unknown", "tbc"]  # 93% dates
    assert kind("d", values) == "date"


def test_too_few_dates_is_not_a_date():
    values = ["2025-01-01", "2025-01-02", "soon", "later", "never", "maybe"]
    assert kind("d", values) != "date"


def test_year_column_is_a_date():
    assert kind("Year", ["2019", "2020", "2021", "2022"]) == "date"
    assert kind("fiscal_year", pd.Series([2021, 2022, 2023])) == "date"


def test_plain_numbers_are_not_dates():
    assert kind("sales", ["2019", "2020", "2021", "2022"]) == "number"


# --- numbers -----------------------------------------------------------------------------

@pytest.mark.parametrize("values,expected", [
    (["1200", "900", "45.5"], [1200, 900, 45.5]),
    (["$1,200", "$900.50", "$45"], [1200, 900.5, 45]),
    (["1,234,567", "12", "8,000"], [1234567, 12, 8000]),
    (["(300)", "450", "-20"], [-300, 450, -20]),
    (["43.9%", "41.2%", "50%"], [43.9, 41.2, 50]),
    (["€ 1.200,50", "€ 900,25", "€ 12"], [1200.5, 900.25, 12]),
    (["₹ 45,000", "₹ 1,20,000", "₹ 12,34,567"], [45000, 120000, 1234567]),  # Indian lakh grouping
])
def test_number_formats(values, expected):
    parsed, share, _ = parse_numbers(text(values))
    assert share == 1.0
    assert parsed.tolist() == pytest.approx(expected)


def test_units_are_recorded():
    assert parse_numbers(text(["43.9%", "41%"]))[2].unit == "%"
    assert parse_numbers(text(["$1", "$2"]))[2].unit == "$"
    assert parse_numbers(text(["1", "2"]))[2].unit is None


def test_mostly_numbers_with_blanks():
    s = text(["10", "20", None, "30", None])
    assert detect_column("x", s).type == "number"


def test_numbers_with_some_words_are_not_numbers():
    values = ["10", "20", "n/a", "30", "pending", "40", "50", "60", "70", "80"]  # 80% numbers
    assert kind("x", values) != "number"


def test_id_columns_are_text():
    assert kind("ticket_id", ["10001", "10002", "10003"]) == "text"
    assert kind("Order No", ["5001", "5002", "5003"]) == "text"
    assert kind("id", pd.Series([1, 2, 3])) == "text"


def test_repeated_ids_stay_numbers():
    # an "id" column with repeats isn't a unique identifier
    assert kind("store_id", ["1", "2", "1", "2"]) == "number"


def test_postcodes_and_phones_are_text():
    assert kind("zip", ["10001", "94105", "60601"]) == "text"
    assert kind("phone", ["9812345678", "9812345679", "9812345670"]) == "text"


# --- category vs text --------------------------------------------------------------------

def test_few_distinct_values_is_a_category():
    assert kind("region", ["North", "South", "North", "East"] * 10) == "category"


def test_many_distinct_free_text_is_text():
    values = [f"Customer said thing number {i}" for i in range(200)]
    assert kind("comment", values) == "text"


def test_cardinality_ratio_rule():
    # 120 distinct values over 1,000 rows (12%) is still a category
    values = [f"Store {i % 120}" for i in range(1000)]
    assert kind("store", values) == "category"


def test_empty_column_is_text_with_zero_confidence():
    info = detect_column("blank", pd.Series([None, None], dtype="string"))
    assert info.type == "text" and info.confidence == 0.0


def test_examples_and_reason_present():
    info = detect_column("sales", text(["$1,200", "$900", "$45", "$7"]))
    assert info.examples == ["$1,200", "$900", "$45"]
    assert "numbers" in info.reason and "$" in info.reason


# --- conversion and overrides --------------------------------------------------------------

def test_convert_builds_typed_frame():
    df = pd.DataFrame({"d": text(["2025-01-01", "2025-02-01"]), "n": text(["$1,000", "(50)"]),
                       "c": text(["North", "South"])})
    cols = detect(df)
    typed = convert(df, cols)
    assert pd.api.types.is_datetime64_any_dtype(typed["d"])
    assert typed["n"].tolist() == [1000.0, -50.0]
    assert typed["c"].tolist() == ["North", "South"]


def test_override_to_number_reports_lost_values():
    df = pd.DataFrame({"x": text(["10", "20", "n/a", "30", "pending"])})
    cols = apply_overrides(df, detect(df), {"x": "number"})
    assert cols[0].type == "number" and cols[0].detected_type == "category" and cols[0].reason == "Set by you."
    typed = convert(df, cols)
    assert typed["x"].tolist()[:2] == [10.0, 20.0]
    assert any("2 values couldn't be read as numbers" in n for n in cols[0].notes)


def test_override_number_to_category():
    df = pd.DataFrame({"rating": text(["1", "2", "3", "2"])})
    cols = apply_overrides(df, detect(df), {"rating": "category"})
    assert convert(df, cols)["rating"].tolist() == ["1", "2", "3", "2"]


def test_suggest_aggregation():
    assert suggest_aggregation("resolution_hours") == "mean"
    assert suggest_aggregation("bounce_rate") == "mean"
    assert suggest_aggregation("csat_score") == "mean"
    assert suggest_aggregation("Sales") == "sum"
    assert suggest_aggregation("sessions") == "sum"


# --- the real samples ----------------------------------------------------------------------

def load(name):
    t = read_table(name, (SAMPLES / name).read_bytes(), max_bytes=10 << 20, max_rows=50_000)
    cols = detect(t.df)
    return t.df, cols, {c.name: c.type for c in cols}


def test_retail_sample_types():
    _, _, types = load("retail_sales.xlsx")
    assert types == {"Month": "date", "Region": "category", "Channel": "category", "Category": "category",
                     "Units": "number", "Sales": "number"}


def test_traffic_sample_types():
    _, cols, types = load("website_traffic.csv")
    assert types["date"] == "date" and types["source"] == "category"
    assert all(types[c] == "number" for c in ["sessions", "users", "pageviews", "conversions", "bounce_rate", "avg_session_seconds"])
    assert next(c for c in cols if c.name == "bounce_rate").number_format.unit == "%"


def test_tickets_sample_types():
    _, _, types = load("support_tickets.csv")
    assert types["ticket_id"] == "text"
    assert types["created_at"] == "date"
    assert all(types[c] == "category" for c in ["category", "priority", "status", "channel", "team"])
    assert types["resolution_hours"] == "number" and types["csat_score"] == "number"


# --- profile -------------------------------------------------------------------------------

def test_profile_has_no_rows_and_no_text_values():
    df, cols, _ = load("support_tickets.csv")
    profile = build_profile(convert(df, cols), cols)
    assert profile["rows"] == len(df)
    blob = json.dumps(profile)
    assert "10001" not in blob  # ticket ids (a text column) never leave the server
    tid = next(c for c in profile["columns"] if c["name"] == "ticket_id")
    assert set(tid) == {"name", "type", "missing", "distinct"}


def test_profile_contents():
    df, cols, _ = load("retail_sales.xlsx")
    profile = build_profile(convert(df, cols), cols)
    by = {c["name"]: c for c in profile["columns"]}
    assert by["Month"]["granularity"] == "month" and by["Month"]["min"] == "2024-01-01" and by["Month"]["max"] == "2025-12-01"
    assert len(by["Region"]["top_values"]) == 5 and by["Region"]["rows_in_other_values"] == 0
    assert by["Sales"]["suggested_agg"] == "sum" and by["Sales"]["sum"] > 0
    json.dumps(profile)  # JSON-safe


def test_profile_daily_granularity():
    df, cols, _ = load("website_traffic.csv")
    by = {c["name"]: c for c in build_profile(convert(df, cols), cols)["columns"]}
    assert by["date"]["granularity"] == "day" and by["date"]["span_days"] == 182
    assert by["bounce_rate"]["unit"] == "%" and by["bounce_rate"]["suggested_agg"] == "mean"


def test_better_direction():
    assert better_direction("resolution_hours") == "down"
    assert better_direction("bounce_rate") == "down"
    assert better_direction("Cost") == "down"
    assert better_direction("Sales") == "up"
    assert better_direction("csat_score") == "up"

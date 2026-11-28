"""The sample datasets: right shape, reproducible, and each story is really in the data."""

import importlib.util
from pathlib import Path

import pandas as pd
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "make_samples.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("make_samples", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def samples(tmp_path_factory):
    out = tmp_path_factory.mktemp("samples")
    paths = _load_script().build(out)
    return {
        "retail": pd.read_excel(paths["retail_sales"]),
        "traffic": pd.read_csv(paths["website_traffic"]),
        "tickets": pd.read_csv(paths["support_tickets"]),
        "paths": paths,
    }


def test_retail_shape(samples):
    df = samples["retail"]
    assert list(df.columns) == ["Month", "Region", "Channel", "Category", "Units", "Sales"]
    assert len(df) == 24 * 5 * 3 * 6
    assert pd.api.types.is_datetime64_any_dtype(df["Month"])  # real Excel dates, not text


def test_traffic_shape(samples):
    df = samples["traffic"]
    assert len(df) == 183 * 5
    assert df["bounce_rate"].str.endswith("%").all()  # text percentages, on purpose


def test_tickets_shape(samples):
    df = samples["tickets"]
    assert 1500 <= len(df) <= 3500
    assert df["ticket_id"].is_unique
    open_rows = df[df["status"].isin(["Open", "In progress"])]
    assert open_rows["resolution_hours"].isna().all()  # open tickets have no resolution time yet


def test_all_within_demo_limits(samples):
    for key in ("retail", "traffic", "tickets"):
        assert len(samples[key]) <= 50_000
    for path in samples["paths"].values():
        assert path.stat().st_size < 10 * 1024 * 1024


def test_reproducible(samples, tmp_path):
    again = _load_script().build(tmp_path)
    pd.testing.assert_frame_equal(samples["retail"], pd.read_excel(again["retail_sales"]))
    pd.testing.assert_frame_equal(samples["traffic"], pd.read_csv(again["website_traffic"]))
    pd.testing.assert_frame_equal(samples["tickets"], pd.read_csv(again["support_tickets"]))


def test_retail_story_north_march_dip(samples):
    df = samples["retail"]
    north = df[df["Region"] == "North"].groupby("Month")["Sales"].sum()
    change = north[pd.Timestamp("2025-03-01")] / north[pd.Timestamp("2025-02-01")] - 1
    assert change < -0.25
    others = df[df["Region"] != "North"].groupby("Month")["Sales"].sum()
    assert others[pd.Timestamp("2025-03-01")] > others[pd.Timestamp("2025-02-01")]  # only the North fell
    total = df.groupby("Month")["Sales"].sum()
    assert total[pd.Timestamp("2025-03-01")] < total[pd.Timestamp("2025-02-01")]    # and it pulled the total down


def test_traffic_story_paid_campaign(samples):
    df = samples["traffic"]
    paid = df[df["source"] == "Paid search"].set_index("date")["sessions"]
    assert paid["2025-09-08":"2025-09-21"].mean() > 2 * paid["2025-08-18":"2025-08-31"].mean()


def test_tickets_story_october_billing(samples):
    df = samples["tickets"]
    month = pd.to_datetime(df["created_at"]).dt.month
    billing = df[df["category"] == "Billing"]
    assert (month[billing.index] == 10).sum() > 2 * (month[billing.index] == 9).sum()


@pytest.mark.parametrize("key", ["retail_sales", "website_traffic", "support_tickets"])
def test_saved_ai_plans_validate_unchanged(key):
    """The plans saved by scripts/plan_samples.py are loaded instead of calling the AI, so they must
    pass the validator as they are: no block dropped or rewritten, every column real."""
    from app.planning.validate import PlanContext, validate
    from app.samples import load_sample, saved_plan

    raw = saved_plan(key)
    if raw is None:
        pytest.skip("no saved plan for this sample")
    ds = load_sample(key)
    spec = validate(raw["spec"], PlanContext(ds.profile), planner="ai")
    assert spec.notes == []
    assert [b.type for b in spec.blocks] == [b["type"] for b in raw["spec"]["blocks"]]
    assert spec.blocks[0].type == "kpi_row" and len(spec.blocks) >= 3
    names = {c.name for c in ds.columns}
    assert spec.measure.column in names and spec.date in names and set(spec.filters) <= names

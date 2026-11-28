"""The HTTP API end to end: upload → plan → dashboard → ask → summary, plus errors, expiry, limits."""

import io

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import samples
from app.config import Settings
from app.limits import limiter
from app.main import create_app


class FakeModel:
    label = "Fake Model"

    def __init__(self, *replies):
        self.replies = list(replies)

    def complete_json(self, system, user, *, timeout, schema=None, max_tokens=2000):
        return self.replies.pop(0)


def make_client(**overrides) -> TestClient:
    settings = Settings(planner_provider="rules", summary_provider="template", **overrides)
    return TestClient(create_app(settings))


@pytest.fixture(autouse=True)
def no_saved_plans(monkeypatch):
    """Most tests check the planner path, so the samples' saved AI plans are hidden by default."""
    monkeypatch.setattr(samples, "saved_plan", lambda key: None)


@pytest.fixture(autouse=True)
def no_rate_limits():
    limiter.reset()
    limiter.enabled = False
    yield
    limiter.enabled = True
    limiter.reset()


@pytest.fixture()
def client():
    with make_client() as c:
        yield c


def csv_upload(client, name, text):
    return client.post("/api/datasets", files={"file": (name, text.encode(), "text/csv")})


# --- samples and the full flow -------------------------------------------------------------

def test_samples_listing(client):
    keys = [s["key"] for s in client.get("/api/samples").json()]
    assert keys == ["retail_sales", "website_traffic", "support_tickets"]


def test_full_flow_on_the_retail_sample(client):
    ds = client.post("/api/samples/retail_sales").json()
    assert ds["rows"] == 2160 and ds["synthetic"] and ds["expires_in_minutes"] == 60
    assert {c["name"]: c["type"] for c in ds["columns"]}["Month"] == "date"

    plan = client.post(f"/api/datasets/{ds['id']}/plan").json()
    assert plan["planned_by"] == "rules" and plan["fallback_reason"] == "not_configured"
    spec = plan["spec"]
    assert spec["blocks"][0]["type"] == "kpi_row"

    dash = client.post(f"/api/datasets/{ds['id']}/dashboard", json={"spec": spec}).json()
    assert set(dash["blocks"]) == {b["id"] for b in spec["blocks"]}
    assert dash["rows"] == 2160 and dash["scope"] == "All dates"
    assert dash["granularity"]["chosen"] == "month" and "quarter" in dash["granularity"]["options"]
    assert set(dash["filter_options"]["categories"]) == set(spec["filters"])

    filters = {"date_from": "2025-01-01", "date_to": "2025-03-31", "categories": {"Region": ["North"]}}
    dash2 = client.post(f"/api/datasets/{ds['id']}/dashboard", json={"spec": spec, "filters": filters}).json()
    assert dash2["rows"] == 3 * 3 * 6 and dash2["scope"] == "1 Jan 2025 to 31 Mar 2025 · Region: North"

    summ = client.post(f"/api/datasets/{ds['id']}/summary", json={"spec": spec, "filters": filters}).json()
    assert summ["written_by"] == "template" and 3 <= len(summ["bullets"]) <= 5
    assert summ["bullets"][0]["text"].startswith("Sales came to") and "down" in summ["bullets"][0]["text"]
    assert summ["facts"] and all({"label", "display", "formula"} <= set(f) for f in summ["facts"])
    for b in summ["bullets"]:
        assert b["spans"] and all(0 <= s["start"] < s["end"] <= len(b["text"]) for s in b["spans"])


def test_ask_adds_a_view(client):
    ds = client.post("/api/samples/retail_sales").json()
    spec = client.post(f"/api/datasets/{ds['id']}/plan").json()["spec"]
    client.app.state.planner = FakeModel({"action": "add", "blocks": [{"type": "histogram", "column": "Units", "question": "How big are orders?"}]})
    r = client.post(f"/api/datasets/{ds['id']}/ask", json={"spec": spec, "request": "how big are orders"}).json()
    assert r["action"] == "add" and len(r["new_ids"]) == 1 and r["planned_by"] == "Fake Model"
    dash = client.post(f"/api/datasets/{ds['id']}/dashboard", json={"spec": r["spec"]}).json()
    assert r["new_ids"][0] in dash["blocks"]


def test_ask_without_ai_says_so(client):
    ds = client.post("/api/samples/retail_sales").json()
    spec = client.post(f"/api/datasets/{ds['id']}/plan").json()["spec"]
    r = client.post(f"/api/datasets/{ds['id']}/ask", json={"spec": spec, "request": "by channel"}).json()
    assert r["action"] == "cannot" and "isn't set up" in r["message"]


def test_ai_plan_is_cached(client):
    ds = client.post("/api/samples/website_traffic").json()
    good = {"measure": {"column": "sessions", "agg": "sum"}, "date": "date",
            "blocks": [{"type": "trend", "date": "date"}, {"type": "bar", "category": "source"}]}
    client.app.state.planner = FakeModel(good)  # one reply only: a second AI call would fail
    a = client.post(f"/api/datasets/{ds['id']}/plan").json()
    b = client.post(f"/api/datasets/{ds['id']}/plan").json()
    assert a["planned_by"] == b["planned_by"] == "Fake Model" and a["spec"] == b["spec"]


def test_saved_sample_plan_is_used(client, monkeypatch):
    saved = {"planned_by": "DeepSeek Flash", "spec": {"measure": {"column": "Sales", "agg": "sum"}, "date": "Month",
             "blocks": [{"type": "kpi_row"}, {"type": "donut", "category": "Channel"}, {"type": "trend", "date": "Month"}]}}
    monkeypatch.setattr(samples, "saved_plan", lambda key: saved if key == "retail_sales" else None)
    ds = client.post("/api/samples/retail_sales").json()
    plan = client.post(f"/api/datasets/{ds['id']}/plan").json()
    assert plan["planned_by"] == "DeepSeek Flash" and [b["type"] for b in plan["spec"]["blocks"]] == ["kpi_row", "trend", "donut"]


def test_tampered_spec_is_revalidated(client):
    ds = client.post("/api/samples/retail_sales").json()
    spec = {"measure": {"column": "Sales", "agg": "sum"}, "date": "Month",
            "blocks": [{"type": "bar", "category": "Region"}, {"type": "bar", "category": "../../etc/passwd"}, {"type": "eval", "code": "x"}]}
    dash = client.post(f"/api/datasets/{ds['id']}/dashboard", json={"spec": spec}).json()
    assert [b["type"] for b in dash["spec"]["blocks"]] == ["kpi_row", "bar"]


# --- uploads -------------------------------------------------------------------------------

def test_upload_csv(client):
    r = csv_upload(client, "shop.csv", "date,store,revenue\n2025-01-01,A,100\n2025-01-02,B,250\n2025-01-03,A,75\n")
    assert r.status_code == 200
    body = r.json()
    assert body["rows"] == 3 and not body["synthetic"]
    assert [c["type"] for c in body["columns"]] == ["date", "category", "number"]


def test_upload_xlsx(client):
    buf = io.BytesIO()
    pd.DataFrame({"Month": pd.to_datetime(["2025-01-01", "2025-02-01"]), "Sales": [10.0, 20.0]}).to_excel(buf, index=False)
    r = client.post("/api/datasets", files={"file": ("a.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert r.status_code == 200 and r.json()["file_type"] == "xlsx"


@pytest.mark.parametrize("name,text,status,code", [
    ("report.pdf", "%PDF-1.4", 415, "unsupported_type"),
    ("empty.csv", "", 400, "empty_file"),
    ("headers.csv", "a,b\n", 400, "no_rows"),
    ("words.csv", "name,city\nAsha,Pune\nRavi,Delhi\n", 422, "no_number_columns"),
])
def test_upload_errors(client, name, text, status, code):
    r = csv_upload(client, name, text)
    assert r.status_code == status and r.json()["code"] == code and r.json()["message"]


def test_upload_too_large():
    with make_client(max_upload_mb=1) as c:
        r = csv_upload(c, "big.csv", "n\n" + "1234567\n" * 200_000)  # about 1.6 MB
    assert r.status_code == 413 and r.json()["code"] == "too_large"


def test_upload_too_many_rows():
    with make_client(max_rows=100) as c:
        r = csv_upload(c, "rows.csv", "n\n" + "1\n" * 150)
    assert r.status_code == 413 and "150 rows" in r.json()["message"]


# --- column types --------------------------------------------------------------------------

def test_retype_clears_the_cached_plan(client):
    ds = client.post("/api/samples/support_tickets").json()
    by_team = {"measure": {"agg": "count"}, "blocks": [{"type": "bar", "category": "team"}, {"type": "trend", "date": "created_at"}]}
    by_score = {"measure": {"agg": "count"}, "blocks": [{"type": "bar", "category": "csat_score"}, {"type": "trend", "date": "created_at"}]}
    client.app.state.planner = FakeModel(by_team, by_score)
    first = client.post(f"/api/datasets/{ds['id']}/plan").json()["spec"]
    out = client.patch(f"/api/datasets/{ds['id']}/columns", json={"types": {"csat_score": "category"}}).json()
    col = next(c for c in out["columns"] if c["name"] == "csat_score")
    assert col["type"] == "category" and col["detected_type"] == "number" and col["reason"] == "Set by you."
    second = client.post(f"/api/datasets/{ds['id']}/plan").json()["spec"]
    # the cache was cleared, so the planner ran again and could use csat_score as a category
    assert [b.get("category") for b in first["blocks"] if b["type"] == "bar"] == ["team"]
    assert [b.get("category") for b in second["blocks"] if b["type"] == "bar"] == ["csat_score"]


def test_retype_unknown_column(client):
    ds = client.post("/api/samples/support_tickets").json()
    r = client.patch(f"/api/datasets/{ds['id']}/columns", json={"types": {"nope": "number"}})
    assert r.status_code == 422 and r.json()["code"] == "unknown_column"


def test_retype_bad_type_is_a_clean_422(client):
    ds = client.post("/api/samples/support_tickets").json()
    r = client.patch(f"/api/datasets/{ds['id']}/columns", json={"types": {"category": "banana"}})
    assert r.status_code == 422 and r.json()["code"] == "bad_request"


# --- privacy: delete and expiry ------------------------------------------------------------

def test_delete_removes_the_file(client):
    ds = client.post("/api/samples/retail_sales").json()
    assert client.delete(f"/api/datasets/{ds['id']}").json() == {"deleted": True}
    r = client.post(f"/api/datasets/{ds['id']}/plan")
    assert r.status_code == 404 and r.json()["code"] == "dataset_not_found"


def test_expired_datasets_are_gone(client):
    now = [1000.0]
    store = client.app.state.store
    store._clock = lambda: now[0]
    ds = client.post("/api/samples/retail_sales").json()
    now[0] += 59 * 60
    assert client.post(f"/api/datasets/{ds['id']}/plan").status_code == 200  # used: the hour restarts
    now[0] += 61 * 60
    assert store.sweep() == 1 and len(store) == 0
    assert client.post(f"/api/datasets/{ds['id']}/plan").status_code == 404


def test_store_keeps_memory_bounded(client):
    store = client.app.state.store
    store.max = 3
    ids = [client.post("/api/samples/website_traffic").json()["id"] for _ in range(5)]
    assert len(store) == 3
    assert client.post(f"/api/datasets/{ids[0]}/plan").status_code == 404
    assert client.post(f"/api/datasets/{ids[-1]}/plan").status_code == 200


# --- limits and odds and ends --------------------------------------------------------------

def test_rate_limit_on_summaries(client):
    ds = client.post("/api/samples/retail_sales").json()
    spec = client.post(f"/api/datasets/{ds['id']}/plan").json()["spec"]
    limiter.enabled = True
    codes = [client.post(f"/api/datasets/{ds['id']}/summary", json={"spec": spec}).status_code for _ in range(13)]
    assert codes[:12] == [200] * 12 and codes[12] == 429
    r = client.post(f"/api/datasets/{ds['id']}/summary", json={"spec": spec})
    assert r.json()["code"] == "rate_limited"


def test_public_config(client):
    cfg = client.get("/api/config").json()
    assert cfg == {"planner": None, "summarizer": None, "max_upload_mb": 10, "max_rows": 50000, "ttl_minutes": 60}


def test_unknown_sample(client):
    r = client.post("/api/samples/nope")
    assert r.status_code == 404 and r.json()["code"] == "sample_not_found"


def test_retail_preview_for_the_front_screen(client):
    p = client.get("/api/samples/retail_sales/preview").json()
    assert len(p["points"]) == 24 and p["points"][-1]["label"] == "Dec 2025"
    assert p["kpis"]["change"]["label"] == "vs Nov 2025" and p["top_region"] == "South"

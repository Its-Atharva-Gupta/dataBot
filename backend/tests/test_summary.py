"""Facts from real dashboards, and the summary service: generate, check, regenerate, drop, top up."""

import json
from datetime import date

import pytest

from app.ai.budget import Budget
from app.ai.providers import AIError
from app.analysis.facts import build_facts
from app.analysis.filters import Filters
from app.blocks.catalogue import compute_block
from app.planning import rules_planner
from app.samples import load_sample
from app.summary import service


class FakeModel:
    label = "Fake Model"

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def complete_json(self, system, user, *, timeout, schema=None, max_tokens=2000):
        self.calls.append(user)
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


@pytest.fixture(scope="module")
def retail():
    ds = load_sample("retail_sales")
    spec = rules_planner.plan(ds.profile)
    return ds, spec


def facts_for(ds, spec, filters=Filters()):
    data = {b.id: compute_block(b, ds.typed, spec.measure, spec.date, filters, ds.units) for b in spec.blocks}
    return build_facts(spec, data)


def names_of(ds):
    return {v for c in ds.profile["columns"] if c["type"] == "category" for v, _ in c["top_values"]}


def run(facts, ds, model, cap=100):
    return service.summarize(facts, known_names=names_of(ds), measure_words="sales", scope="All rows", title="Retail sales",
                             model=model, budget=Budget(cap), visitor="v1", timeout=5)


# --- facts ---------------------------------------------------------------------------------

def test_facts_from_the_retail_dashboard(retail):
    ds, spec = retail
    facts = facts_for(ds, spec)
    ids = {f.id for f in facts}
    assert {"kpi.total", "kpi.latest", "kpi.change_pct", "kpi.change_abs", "kpi.previous"} <= ids
    by = {f.id: f for f in facts}
    assert by["kpi.latest"].names == ["Dec 2025"] and by["kpi.change_pct"].display == "+8.2%"
    assert any(i.endswith(".driver_abs") for i in ids) and any(i.endswith(".riser") for i in ids)
    json.dumps([f.to_dict() for f in facts])
    assert len(facts) <= 40


def test_north_march_story_is_in_the_facts(retail):
    ds, spec = retail
    facts = facts_for(ds, spec, Filters(date_to=date(2025, 3, 31)))
    driver = next(f for f in facts if f.id.endswith(".driver_abs"))
    assert driver.names[0] == "North" and driver.value < 0
    assert next(f for f in facts if f.id == "kpi.change_pct").value < 0


def test_north_story_survives_a_plan_without_a_breakdown_over_time():
    """The AI's retail plan has no performers or stacked block, so the "biggest move" has to come
    from the KPI change itself, explained over the plan's filter columns."""
    from app.api import _compute, _spec
    from app.samples import saved_plan

    ds = load_sample("retail_sales")
    raw = saved_plan("retail_sales")
    if raw is None:
        pytest.skip("no saved AI plan for the retail sample")
    spec = _spec(ds, raw["spec"])
    assert not any(b.type in ("performers", "stacked") for b in spec.blocks)
    facts = build_facts(spec, _compute(ds, spec, Filters(date_from=date(2025, 1, 1), date_to=date(2025, 3, 31))))
    driver = next(f for f in facts if f.id.endswith(".driver_abs"))
    assert driver.id == "kpi.region.driver_abs" and driver.names == ["North", "Mar 2025", "Feb 2025"] and driver.value < 0
    by = {f.id: f for f in facts}
    assert -60 < by["kpi.region.driver_pct"].value < -40  # the generator halves North's March sales
    texts = [b.text for b in service.template_bullets(facts, "Sales", names_of(ds))]
    assert any(t.startswith("The biggest move was North, down") for t in texts)


def test_the_model_gets_facts_only(retail):
    ds, spec = retail
    facts = facts_for(ds, spec)
    model = FakeModel({"bullets": []})
    run(facts, ds, model)
    sent = model.calls[0]
    payload = json.loads(sent.split("Facts (JSON):\n", 1)[1])
    assert set(payload[0]) == {"id", "label", "value", "names"}
    assert "Clothing" not in sent or any("Clothing" in f.names for f in facts)  # no rows, only fact names


# --- template writer -----------------------------------------------------------------------

def test_template_bullets_all_pass_and_cite(retail):
    ds, spec = retail
    facts = facts_for(ds, spec)
    bullets = service.template_bullets(facts, "sales", names_of(ds))
    assert len(bullets) >= 3 and all(b.ok and b.spans for b in bullets)
    assert bullets[0].text == "Sales came to 237,809 in Dec 2025, up 8.2% on Nov 2025."


def test_no_model_writes_template_summary(retail):
    ds, spec = retail
    r = run(facts_for(ds, spec), ds, None)
    assert r.written_by == "template" and r.fallback_reason == "not_configured"
    assert 3 <= len(r.bullets) <= 5 and all(b.source == "template" for b in r.bullets)
    assert r.facts and all("formula" in f for f in r.facts)


# --- the AI path ---------------------------------------------------------------------------

def test_good_ai_bullets_are_kept(retail):
    ds, spec = retail
    facts = facts_for(ds, spec)
    by = {f.id: f for f in facts}
    reply = {"bullets": [
        {"text": f"Sales rose {by['kpi.change_pct'].display.lstrip('+')} in Dec 2025, to {by['kpi.latest'].display}.", "fact_ids": ["kpi.change_pct", "kpi.latest"]},
        {"text": f"Across the period sales totalled {by['kpi.total'].display}.", "fact_ids": ["kpi.total"]},
        {"text": "Sales were up 8% on Nov 2025.", "fact_ids": ["kpi.change_pct"]},
    ]}
    r = run(facts, ds, FakeModel(reply))
    assert r.written_by == "Fake Model" and r.stats["passed_first"] == 3 and r.stats["topped_up"] == 0
    assert all(b.source == "ai" for b in r.bullets)


def test_failed_bullet_is_regenerated(retail):
    ds, spec = retail
    facts = facts_for(ds, spec)
    first = {"bullets": [
        {"text": "Sales rose 8.2% in Dec 2025.", "fact_ids": ["kpi.change_pct"]},
        {"text": "Sales rose 30% across the year.", "fact_ids": []},           # invented
        {"text": f"Sales totalled {next(f for f in facts if f.id == 'kpi.total').display}.", "fact_ids": ["kpi.total"]},
    ]}
    second = {"bullets": [{"text": "Sales were 237,809 in Dec 2025.", "fact_ids": ["kpi.latest"]}]}
    model = FakeModel(first, second)
    r = run(facts, ds, model)
    assert r.stats == {"generated": 3, "passed_first": 2, "regenerated": 1, "dropped": 0, "topped_up": 0}
    assert "failed the number check" in model.calls[1] and "30%" in model.calls[1]
    assert all("30%" not in b.text for b in r.bullets)


def test_still_failing_bullets_are_dropped_and_topped_up(retail):
    ds, spec = retail
    facts = facts_for(ds, spec)
    bad = {"bullets": [{"text": "Sales rose 99% in Dec 2025.", "fact_ids": []}, {"text": "Sales fell 8.2% in Dec 2025.", "fact_ids": ["kpi.change_pct"]}]}
    r = run(facts, ds, FakeModel(bad, {"bullets": [{"text": "Sales jumped 50%.", "fact_ids": []}]}))
    assert r.stats["dropped"] == 2 and r.stats["topped_up"] >= 3
    assert len(r.bullets) >= 3 and all(b.source == "template" for b in r.bullets)
    assert r.written_by == "template"  # nothing the AI wrote survived, so the page must not credit it


def test_ai_error_falls_back(retail):
    ds, spec = retail
    r = run(facts_for(ds, spec), ds, FakeModel(AIError("APITimeoutError")))
    assert r.written_by == "template" and r.fallback_reason == "timeout" and len(r.bullets) >= 3


def test_daily_cap_falls_back(retail):
    ds, spec = retail
    model = FakeModel()
    r = run(facts_for(ds, spec), ds, model, cap=0)
    assert r.fallback_reason == "daily_cap" and model.calls == []


def test_dashes_and_list_markers_are_tidied(retail):
    ds, spec = retail
    facts = facts_for(ds, spec)
    reply = {"bullets": [{"text": "- Sales rose 8.2% in Dec 2025 \u2014 a solid month.", "fact_ids": ["kpi.change_pct"]}]}
    r = run(facts, ds, FakeModel(reply, {"bullets": []}))
    assert r.bullets[0].text == "Sales rose 8.2% in Dec 2025, a solid month."


def test_at_most_five_bullets(retail):
    ds, spec = retail
    facts = facts_for(ds, spec)
    reply = {"bullets": [{"text": f"Sales rose 8.2% in Dec 2025 (note {chr(97 + i)}).", "fact_ids": ["kpi.change_pct"]} for i in range(7)]}
    r = run(facts, ds, FakeModel(reply))
    assert len(r.bullets) == 5

"""HTTP routes. Endpoints are plain `def`, so FastAPI runs them in a worker thread and a slow AI call
never blocks other visitors."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, File, Request, UploadFile
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app import errors, limits, samples
from app.analysis import periods
from app.analysis.facts import build_facts
from app.analysis.filters import Filters, filter_options
from app.blocks.catalogue import compute_block
from app.dataset import Dataset, build_dataset
from app.detect import ColumnType
from app.limits import limiter
from app.planning import ai_planner
from app.planning.spec import DashboardSpec
from app.planning.validate import PlanContext, measure_words, validate
from app.summary import service

router = APIRouter(prefix="/api")
CHUNK = 1 << 16


# --- request bodies ------------------------------------------------------------------------

class ColumnsIn(BaseModel):
    types: dict[str, ColumnType]


class DashboardIn(BaseModel):
    spec: dict
    filters: Filters = Field(default_factory=Filters)
    granularity: periods.Granularity | None = None


class AskIn(BaseModel):
    spec: dict
    request: str = Field(max_length=2000)


# --- helpers -------------------------------------------------------------------------------

def _state(request: Request):
    return request.app.state


def _dataset_out(ds: Dataset, request: Request) -> dict:
    st = _state(request)
    return {
        "id": ds.id,
        "filename": ds.filename,
        "file_type": ds.file_type,
        "sheet": ds.sheet,
        "rows": int(len(ds.typed)),
        "columns": [{
            "name": c.name, "type": c.type, "detected_type": c.detected_type or c.type, "confidence": c.confidence,
            "examples": c.examples, "reason": c.reason, "notes": c.notes, "missing": c.missing, "distinct": c.distinct,
            "unit": c.number_format.unit if c.number_format else None,
        } for c in ds.columns],
        "notes": ds.notes,
        "sample": ds.sample,
        "synthetic": ds.sample is not None,
        "expires_in_minutes": round(st.store.expires_in(ds) / 60),
    }


def _spec(ds: Dataset, raw: dict) -> DashboardSpec:
    """Specs come back from the browser, so they're validated again, never trusted."""
    return validate(raw, PlanContext(ds.profile), planner=raw.get("planner", "rules") if isinstance(raw, dict) else "rules")


def _scope(ds: Dataset, spec: DashboardSpec, f: Filters) -> str:
    parts = []
    lo, hi = f.date_from, f.date_to
    if lo and hi and lo > hi:
        lo, hi = hi, lo
    day = lambda d: f"{d.day} {d.strftime('%b %Y')}"
    if spec.date and (lo or hi):
        parts.append(f"{day(lo) if lo else 'Start'} to {day(hi) if hi else 'end'}")
    else:
        parts.append("All dates" if spec.date else "All rows")
    for col, values in f.categories.items():
        if values:
            parts.append(f"{col}: {', '.join(values[:5])}" + (f" and {len(values) - 5} more" if len(values) > 5 else ""))
    return " · ".join(parts)


def _names(ds: Dataset) -> set[str]:
    out: set[str] = set()
    for c in ds.columns:
        if c.type == "category":
            out.update(str(v) for v in ds.typed[c.name].dropna().unique()[:2000])
    return out


def _compute(ds: Dataset, spec: DashboardSpec, f: Filters, granularity=None) -> dict:
    return {b.id: compute_block(b, ds.typed, spec.measure, spec.date, f, ds.units, granularity, driver_columns=spec.filters)
            for b in spec.blocks}


async def _read_upload(file: UploadFile, max_bytes: int) -> bytes:
    """Read in chunks and stop as soon as the cap is passed, so a huge upload is never held whole."""
    data = bytearray()
    while chunk := await file.read(CHUNK):
        data.extend(chunk)
        if len(data) > max_bytes:
            raise errors.too_large(max_bytes // (1024 * 1024))
    return bytes(data)


# --- routes --------------------------------------------------------------------------------

@router.get("/samples")
def list_samples() -> list[dict]:
    return samples.listing()


@router.get("/samples/retail_sales/preview")
def retail_preview() -> dict:
    """Real figures from the retail sample for the front screen's chart and headline strip.
    Calculated once per process; no dataset is stored for the visitor."""
    return _retail_preview()


@lru_cache(maxsize=1)
def _retail_preview() -> dict:
    from app.planning.spec import KpiRow, MeasureSpec, Trend
    ds = samples.load_sample("retail_sales")
    m = MeasureSpec(column="Sales", agg="sum")
    trend = compute_block(Trend(date="Month"), ds.typed, m, "Month", Filters(), ds.units)
    kpis = compute_block(KpiRow(kpis=["total", "latest", "change"]), ds.typed, m, "Month", Filters(), ds.units)["kpis"]
    by_region = ds.typed.groupby("Region")["Sales"].sum().sort_values(ascending=False)
    return {"points": [{"label": p["label"], "short": p["short"], "value": p["value"]} for p in trend["points"]],
            "kpis": {k["kind"]: {"label": k["label"], "display": k["display"]} for k in kpis},
            "top_region": str(by_region.index[0])}


@router.post("/samples/{key}")
@limiter.limit(limits.UPLOAD)
def open_sample(key: str, request: Request) -> dict:
    if key not in samples.SAMPLES:
        raise errors.AppError("sample_not_found", "There is no sample with that name.", 404)
    ds = _state(request).store.put(samples.load_sample(key))
    return _dataset_out(ds, request)


@router.post("/datasets")
@limiter.limit(limits.UPLOAD)
async def upload(request: Request, file: UploadFile = File(...)) -> dict:
    s = _state(request).settings
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > s.max_upload_bytes + 1_000_000:
        raise errors.too_large(s.max_upload_mb)
    data = await _read_upload(file, s.max_upload_bytes)
    # parsing a large file takes about a second: do it off the event loop
    ds = await run_in_threadpool(build_dataset, file.filename or "", data, max_bytes=s.max_upload_bytes, max_rows=s.max_rows)
    _state(request).store.put(ds)
    return _dataset_out(ds, request)


@router.patch("/datasets/{dataset_id}/columns")
@limiter.limit(limits.DASHBOARD)
def set_columns(dataset_id: str, body: ColumnsIn, request: Request) -> dict:
    ds = _state(request).store.get(dataset_id)
    ds.retype(body.types)
    return _dataset_out(ds, request)


@router.post("/datasets/{dataset_id}/plan")
@limiter.limit(limits.PLAN)
def plan(dataset_id: str, request: Request) -> dict:
    st = _state(request)
    ds = st.store.get(dataset_id)
    if "plan" not in ds.plans:
        saved = samples.saved_plan(ds.sample) if ds.sample and all(c.type == c.detected_type for c in ds.columns) else None
        if saved:
            spec = validate(saved["spec"], PlanContext(ds.profile), planner="ai")
            result = ai_planner.PlanResult(spec, saved["planned_by"])
        else:
            result = ai_planner.plan(ds.profile, st.planner, st.budget, limits.visitor_id(request), st.settings.planner_timeout_seconds)
        ds.plans["plan"] = result
    r: ai_planner.PlanResult = ds.plans["plan"]
    return {"spec": r.spec.model_dump(), "planned_by": r.planned_by, "fallback_reason": r.fallback_reason}


@router.post("/datasets/{dataset_id}/ask")
@limiter.limit(limits.ASK)
def ask(dataset_id: str, body: AskIn, request: Request) -> dict:
    st = _state(request)
    ds = st.store.get(dataset_id)
    current = _spec(ds, body.spec)
    r = ai_planner.ask(ds.profile, current, body.request, st.planner, st.budget, limits.visitor_id(request),
                       st.settings.planner_timeout_seconds)
    return {"action": r.action, "spec": r.spec.model_dump(), "message": r.message, "new_ids": r.new_ids,
            "planned_by": r.planned_by, "fallback_reason": r.fallback_reason}


@router.post("/datasets/{dataset_id}/dashboard")
@limiter.limit(limits.DASHBOARD)
def dashboard(dataset_id: str, body: DashboardIn, request: Request) -> dict:
    ds = _state(request).store.get(dataset_id)
    spec = _spec(ds, body.spec)
    data = _compute(ds, spec, body.filters, body.granularity)
    any_block = next(iter(data.values()), {})
    return {
        "spec": spec.model_dump(),
        "blocks": data,
        "rows": any_block.get("row_count", 0),
        "total_rows": int(len(ds.typed)),
        "scope": _scope(ds, spec, body.filters),
        "filter_options": filter_options(ds.typed, spec.filters, spec.date),
        "granularity": _granularity(ds, spec, body),
    }


def _granularity(ds: Dataset, spec: DashboardSpec, body: DashboardIn) -> dict | None:
    if not spec.date:
        return None
    dates = ds.typed[spec.date].dropna()
    native = periods.native_granularity(dates)
    chosen = periods.choose_granularity(dates, body.granularity)
    options = [g for g in periods.ORDER[periods.ORDER.index(native):] if periods.count_periods(dates, g) >= 2]
    return {"chosen": chosen, "options": options}


@router.post("/datasets/{dataset_id}/summary")
@limiter.limit(limits.SUMMARY)
def summary(dataset_id: str, body: DashboardIn, request: Request) -> dict:
    st = _state(request)
    ds = st.store.get(dataset_id)
    spec = _spec(ds, body.spec)
    facts = build_facts(spec, _compute(ds, spec, body.filters, body.granularity))
    scope = _scope(ds, spec, body.filters)
    r = service.summarize(facts, known_names=_names(ds), measure_words=measure_words(spec.measure), scope=scope,
                          title=spec.title, model=st.summarizer, budget=st.budget, visitor=limits.visitor_id(request),
                          timeout=st.settings.summary_timeout_seconds)
    return {**r.to_dict(), "scope": scope}


@router.delete("/datasets/{dataset_id}")
def delete(dataset_id: str, request: Request) -> dict:
    return {"deleted": _state(request).store.delete(dataset_id)}

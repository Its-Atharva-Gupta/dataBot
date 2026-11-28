"""Check a dashboard spec against the data and the block rules, fix what can be fixed, drop what
can't, and say what changed. Every plan, AI or rules, passes through here before anything is drawn."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field

from pydantic import TypeAdapter, ValidationError

from app.detect import suggest_aggregation
from app.planning import layout
from app.planning.spec import (Bar, Block, DashboardSpec, Donut, Heatmap, KpiRow, MeasureSpec, Performers, Table,
                               Trend)

MAX_BLOCKS = 8          # besides the KPI row
MAX_FILTERS = 3
FILTER_DISTINCT = (2, 50)
QUESTION_MAX = 70
_block_adapter = TypeAdapter(Block)
_CTRL = re.compile(r"[\x00-\x1f\x7f<>]")


@dataclass
class PlanContext:
    """What validation knows about the data: the profile (types, counts, ranges)."""
    profile: dict
    cols: dict[str, dict] = field(init=False)

    def __post_init__(self):
        self.cols = {c["name"]: c for c in self.profile["columns"]}

    def of(self, *types: str) -> list[str]:
        return [n for n, c in self.cols.items() if c["type"] in types]

    def is_(self, name: str | None, *types: str) -> bool:
        return bool(name) and name in self.cols and self.cols[name]["type"] in types

    def distinct(self, name: str) -> int:
        return int(self.cols[name]["distinct"])


def validate(raw: dict | DashboardSpec, pc: PlanContext, planner: str = "rules") -> DashboardSpec:
    data = raw.model_dump() if isinstance(raw, DashboardSpec) else dict(raw or {})
    notes: list[str] = list(data.get("notes") or []) if isinstance(raw, DashboardSpec) else []

    measure = _measure(data.get("measure"), pc, notes, where="dashboard")
    date = data.get("date")
    if not pc.is_(date, "date"):
        if date:
            notes.append(f"Ignored date column '{date}': not a date column.")
        dates = pc.of("date")
        date = max(dates, key=pc.distinct) if dates else None

    filters: list[str] = []
    for f in data.get("filters") or []:
        if pc.is_(f, "category") and FILTER_DISTINCT[0] <= pc.distinct(f) <= FILTER_DISTINCT[1] and f not in filters:
            filters.append(f)
        else:
            notes.append(f"Dropped filter '{f}'.")
    filters = filters[:MAX_FILTERS]

    blocks = []
    kpi_row: KpiRow | None = None
    for i, rb in enumerate(data.get("blocks") or []):
        try:
            b = _block_adapter.validate_python(rb)
        except ValidationError:
            t = rb.get("type") if isinstance(rb, dict) else None
            notes.append(f"Dropped block {i + 1} ({t or 'unknown type'}): not a valid block.")
            continue
        fixed = _fix_block(b, measure, date, pc, notes)
        if fixed is None:
            continue
        if fixed.type == "kpi_row":
            if kpi_row is None:
                kpi_row = fixed
            else:
                notes.append("Dropped a second KPI row.")
            continue
        blocks.append(fixed)

    if kpi_row is None:
        kpi_row = _fix_block(KpiRow(), measure, date, pc, notes)

    # One of each identical block; your brief's order: KPIs, then the trend, then breakdowns.
    unique, seen = [], set()
    for b in blocks:
        key = _content_key(b)
        if key in seen:
            notes.append(f"Dropped a duplicate {b.type} block.")
            continue
        seen.add(key)
        unique.append(b)
    trends = [b for b in unique if b.type == "trend"]
    others = [b for b in unique if b.type != "trend"]
    ordered = trends + others
    if len(ordered) > MAX_BLOCKS:
        notes.append(f"Kept the first {MAX_BLOCKS} blocks of {len(ordered)}.")
        ordered = ordered[:MAX_BLOCKS]

    final = [kpi_row] + ordered
    for b in final:
        b.id = _block_id(b)
    layout.pack(final)
    title = dashboard_title(str(data.get("title") or ""))
    return DashboardSpec(title=title, measure=measure, date=date, filters=filters, blocks=final,
                         planner="ai" if planner == "ai" else "rules", notes=notes)


# --- pieces -------------------------------------------------------------------------------

def _measure(m, pc: PlanContext, notes: list[str], where: str) -> MeasureSpec:
    try:
        spec = MeasureSpec.model_validate(m) if m is not None else None
    except ValidationError:
        spec = None
    if spec and spec.agg == "count":
        return MeasureSpec(column=None, agg="count")
    if spec and pc.is_(spec.column, "number"):
        wanted = suggest_aggregation(spec.column)
        if wanted == "mean" and spec.agg == "sum":
            notes.append(f"Changed {where} measure to the average of {spec.column}: adding it up means nothing.")
            spec.agg = "mean"
        return spec
    numbers = pc.of("number")
    if spec and spec.column:
        notes.append(f"Ignored {where} measure '{spec.column}': not a number column.")
    if not numbers:
        return MeasureSpec(column=None, agg="count")
    best = default_measure_column(pc)
    return MeasureSpec(column=best, agg=suggest_aggregation(best))


# Money first, then activity, then quantities: "Sales" beats "Units" whatever the column order.
_PREFERRED = [
    re.compile(r"(sales|revenue|amount|turnover|income|profit|spend|cost|value)", re.I),
    re.compile(r"(visits|sessions|users|tickets|orders|signups|leads|conversions)", re.I),
    re.compile(r"(units|quantity|qty|count|volume)", re.I),
]


def default_measure_column(pc: PlanContext) -> str | None:
    numbers = pc.of("number")
    if not numbers:
        return None
    for tier in _PREFERRED:
        hits = [n for n in numbers if tier.search(n)]
        if hits:
            return hits[0]
    sums = [n for n in numbers if suggest_aggregation(n) == "sum"]
    return (sums or numbers)[0]


def _block_measure(b, dashboard: MeasureSpec, pc: PlanContext, notes: list[str]) -> MeasureSpec:
    if b.measure is None:
        return dashboard
    b.measure = _measure(b.measure.model_dump(), pc, notes, where=f"{b.type} block")
    if b.measure == dashboard:
        b.measure = None  # spelling out the dashboard's own measure is the same view: same id, caught as a duplicate
        return dashboard
    return b.measure


def _fix_block(b, measure: MeasureSpec, date: str | None, pc: PlanContext, notes: list[str]):
    m = _block_measure(b, measure, pc, notes)
    additive = m.agg in ("sum", "count")
    cat = lambda name: pc.is_(name, "category")
    num = lambda name: pc.is_(name, "number")
    drop = lambda why: notes.append(f"Dropped {b.type} block: {why}.") or None

    t = b.type
    if t == "kpi_row":
        b.size = "full"
        kinds: list[str] = []
        for k in b.kpis:
            if k in kinds:
                continue
            if k in ("latest", "change") and not date:
                notes.append(f"Removed KPI '{k}': there is no date column.")
                continue
            if k == "total" and m.agg == "mean":
                notes.append("Replaced KPI 'total' with 'count': a total of an average means nothing.")
                k = "count"
                if k in kinds:
                    continue
            if k in ("average", "max", "min") and m.agg == "count":
                continue
            kinds.append(k)
        defaults = (["average", "latest", "change", "count"] if m.agg == "mean" else ["total", "average", "latest", "change"]) \
            if date else (["average", "count", "max", "min"] if m.agg == "mean" else ["total", "average", "max", "min"])
        if m.agg == "count":
            defaults = ["total", "latest", "change"] if date else ["total"]
        for k in defaults:
            if len(kinds) >= 2:
                break
            if k not in kinds:
                kinds.append(k)
        b.kpis = kinds[:4]

    elif t == "trend":
        if not pc.is_(b.date, "date"):
            if not date:
                return drop("there is no date column")
            b.date = date
        if b.split and not cat(b.split):
            notes.append(f"Removed trend split '{b.split}': not a category.")
            b.split = None
        if b.size not in ("full", "two-thirds"):
            b.size = "two-thirds"

    elif t == "bar":
        if not cat(b.category):
            return drop(f"'{b.category}' is not a category")
        b.top = max(3, min(b.top, 10))

    elif t == "stacked":
        x_ok = pc.is_(b.x, "date", "category")
        if not x_ok or not cat(b.series) or b.x == b.series:
            return drop("needs a date or category on x and a different category for the series")
        if not additive:
            if pc.is_(b.x, "date"):
                notes.append("Changed stacked block to a split trend: averages can't be stacked.")
                return _fix_block(Trend(date=b.x, split=b.series, size="full", question=b.question, measure=b.measure), measure, date, pc, notes)
            notes.append("Changed stacked block to a table: averages can't be stacked.")
            return _fix_block(Table(rows=b.x, cols=b.series, size=b.size, question=b.question, measure=b.measure), measure, date, pc, notes)

    elif t == "histogram":
        if not num(b.column):
            return drop(f"'{b.column}' is not a number column")

    elif t == "donut":
        if not cat(b.category):
            return drop(f"'{b.category}' is not a category")
        if not additive or not (2 <= pc.distinct(b.category) <= 5):
            why = "averages aren't parts of a whole" if not additive else f"{pc.distinct(b.category)} slices is too many for a donut"
            notes.append(f"Changed donut to a bar chart: {why}.")
            return _fix_block(Bar(category=b.category, size=b.size, question=b.question, measure=b.measure), measure, date, pc, notes)

    elif t == "heatmap":
        if b.mode == "categories":
            if not (cat(b.rows) and cat(b.cols)) or b.rows == b.cols:
                return drop("needs two different categories")
        else:
            if not pc.is_(b.rows, "date"):
                if not date:
                    return drop("there is no date column")
                b.rows = date
            if b.mode == "weekday_hour" and not pc.cols[b.rows].get("has_time"):
                notes.append("Changed heatmap to weekday by week: the dates have no times.")
                b.mode = "weekday_week"

    elif t == "scatter":
        if not (num(b.x) and num(b.y)) or b.x == b.y:
            return drop("needs two different number columns")
        if b.color and (not cat(b.color) or pc.distinct(b.color) > 3):
            notes.append(f"Removed scatter colour '{b.color}': needs a category with at most 3 values.")
            b.color = None

    elif t == "performers":
        if not cat(b.category):
            return drop(f"'{b.category}' is not a category")
        b.n = max(1, min(b.n, 10))
        b.size = "full" if b.size in ("third",) else b.size

    elif t == "table":
        if not cat(b.rows):
            return drop(f"'{b.rows}' is not a category")
        if b.cols and (not cat(b.cols) or b.cols == b.rows):
            b.cols = None

    q = _clean_text(b.question, QUESTION_MAX)
    if not q or re.search(r"\d", q):
        if q:
            notes.append(f"Replaced a {b.type} title that contained digits (titles never carry figures).")
        q = default_question(b, m)
    b.question = q
    return b


_TITLE_TAIL = re.compile(r"[\s,:;\-]+(dashboard|overview|report|summary|analysis)\W*$", re.I)


def dashboard_title(raw: str) -> str:
    """The page shows the title as "<subject>, over time.", so keep just the subject: "Sales
    Performance Dashboard" becomes "Sales Performance". Titles with digits are dropped (the page
    then uses the file name), because no unchecked figure may reach the page."""
    t = _clean_text(raw, 60).rstrip(".!? ")
    t = _TITLE_TAIL.sub("", t).strip()
    if re.search(r"\d", t) or t.lower() in ("dashboard", "overview", "report"):
        return ""
    return t


def _clean_text(s: str, limit: int) -> str:
    s = re.sub(r"<[^>]*>", " ", s or "")      # titles are plain text: drop markup entirely
    s = _CTRL.sub(" ", s).strip()
    s = re.sub(r"\s+", " ", s)
    if len(s) > limit:
        s = s[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return s


def human(name: str | None) -> str:
    """resolution_hours -> resolution hours; leaves 'Sales' and 'Order Value' alone."""
    return re.sub(r"[_]+", " ", str(name or "")).strip()


def measure_words(m: MeasureSpec) -> str:
    if m.agg == "count":
        return "the number of rows"
    return f"average {human(m.column)}" if m.agg == "mean" else human(m.column)


def default_question(b, m: MeasureSpec) -> str:
    w = measure_words(m)
    t = b.type
    if t == "kpi_row":
        return "Where do things stand?"
    if t == "trend":
        return f"How did {w} change over time?" if not b.split else f"How did {w} move for each {human(b.split)}?"
    if t == "bar":
        return f"Which {human(b.category)} has the {'highest' if m.agg == 'mean' else 'most'} {w}?"
    if t == "stacked":
        return f"What makes up {w} in each {human(b.x)}?"
    if t == "histogram":
        return f"How is {human(b.column)} spread out?"
    if t == "donut":
        return f"What share of {w} comes from each {human(b.category)}?"
    if t == "heatmap":
        return f"When is {w} highest?" if b.mode != "categories" else f"Where is {w} highest by {human(b.rows)} and {human(b.cols)}?"
    if t == "scatter":
        return f"Does {human(b.y)} rise with {human(b.x)}?"
    if t == "performers":
        return f"Which {human(b.category)} leads, and which lags?"
    return f"How does {w} vary by {human(b.rows)}" + (f" and {human(b.cols)}?" if b.cols else "?")


def _content_key(b) -> str:
    d = b.model_dump(exclude={"id", "size", "question"})
    return json.dumps(d, sort_keys=True, default=str)


def _block_id(b) -> str:
    return f"{b.type}-{hashlib.sha1(_content_key(b).encode()).hexdigest()[:8]}"

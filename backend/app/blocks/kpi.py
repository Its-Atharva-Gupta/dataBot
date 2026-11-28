"""KPI row: total, average, latest period, change vs previous period, count, highest, lowest.

Every KPI carries a formula in words, which the "How this was calculated" dialog shows."""

from __future__ import annotations

from typing import Literal

from app.analysis import periods
from app.analysis.format import fmt, fmt_pct, fmt_signed
from app.analysis.measures import Context, aggregate, as_float

KpiKind = Literal["total", "average", "latest", "change", "count", "max", "min"]
NEEDS_DATE = {"latest", "change"}
NEEDS_COLUMN = {"average", "max", "min"}
UNIT_WORD = {"day": "day", "week": "week", "month": "month", "quarter": "quarter", "year": "year"}


class KpiError(ValueError):
    pass


def compute(ctx: Context, kinds: list[KpiKind], unit: str | None = None) -> list[dict]:
    return [compute_one(ctx, k, unit) for k in kinds]


def compute_one(ctx: Context, kind: KpiKind, unit: str | None = None) -> dict:
    m = ctx.measure
    col = m.column
    name = (col or "").replace("_", " ")  # for labels; formulas keep the exact column name
    n = len(ctx.rows)
    if kind in NEEDS_DATE and not ctx.date_col:
        raise KpiError(f"'{kind}' needs a date column")
    if kind in NEEDS_COLUMN and not col:
        raise KpiError(f"'{kind}' needs a number column")
    if kind == "total" and m.agg == "mean":
        raise KpiError("a total of an averaged measure means nothing")

    if kind == "total":
        value = aggregate(ctx.rows, m)
        label = "Rows" if m.agg == "count" else f"Total {name}"
        formula = "Count of rows" if m.agg == "count" else f"Sum of {col} over {n:,} rows"
        return _kpi(kind, label, value, unit if m.agg != "count" else None, formula=formula, note=f"{n:,} rows")

    if kind == "count":
        return _kpi(kind, "Rows", float(n), None, formula="Count of rows after filters")

    if kind == "average":
        v = ctx.rows[col].dropna()
        value = as_float(v.mean()) if len(v) else None
        return _kpi(kind, f"Average {name}", value, unit, formula=f"Sum of {col} ÷ {len(v):,} rows with a value",
                    note="per row")

    if kind in ("max", "min"):
        v = ctx.rows[col].dropna()
        value = as_float(v.max() if kind == "max" else v.min()) if len(v) else None
        word = "Highest" if kind == "max" else "Lowest"
        return _kpi(kind, f"{word} {name}", value, unit, formula=f"{word} single value of {col}")

    latest, prev = ctx.latest_and_previous()
    g = ctx.granularity
    if latest is None:
        return _kpi(kind, "Latest" if kind == "latest" else "Change", None, unit, formula="No dated rows",
                    note="No dated rows in this selection")
    l_val = ctx.value_in_period(latest)
    l_label = periods.label(latest, g)
    partial = ctx.partial(latest)
    partial_note = f" · partial {UNIT_WORD[g]}" if partial else ""

    if kind == "latest":
        return _kpi(kind, l_label, l_val, unit if m.agg != "count" else None,
                    formula=f"{m.describe()} where {ctx.date_col} is in {l_label}",
                    note=f"Latest {UNIT_WORD[g]}{partial_note}", partial=partial, period=latest.date().isoformat())

    p_val = ctx.value_in_period(prev)
    p_label = periods.label(prev, g)
    ch = periods.change(l_val, p_val)
    shown_unit = unit if m.agg != "count" else None
    if ch.pct is not None:
        formula = f"({fmt(ch.latest, shown_unit)} − {fmt(ch.previous, shown_unit)}) ÷ {fmt(ch.previous, shown_unit)}, {l_label} vs {p_label}"
        note = f"{fmt_signed(ch.abs, shown_unit)} on {p_label}{partial_note}"
    elif ch.reason == "previous_zero":
        formula = f"{p_label} was 0, so a percentage can't be calculated"
        note = f"{p_label} was 0"
    else:
        formula = f"No data for {p_label}, the period before {l_label}"
        note = f"No data for {p_label}"
    out = _kpi(kind, f"vs {p_label}", ch.pct, "%", formula=formula, note=note, partial=partial)
    out["change"] = {"abs": ch.abs, "pct": ch.pct, "direction": ch.direction, "reason": ch.reason,
                     "latest": ch.latest, "previous": ch.previous, "latest_label": l_label, "previous_label": p_label}
    out["display"] = fmt_pct(ch.pct, signed=True) if ch.pct is not None else "n/a"
    return out


def _kpi(kind: str, label: str, value: float | None, unit: str | None, *, formula: str, note: str | None = None,
         partial: bool = False, period: str | None = None) -> dict:
    return {"kind": kind, "label": label, "value": value, "unit": unit, "display": fmt(value, unit),
            "note": note, "formula": formula, "partial": partial, "period": period}

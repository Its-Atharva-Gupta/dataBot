"""Top and bottom performers: categories ranked by the measure, with share of total and the change
against the previous period."""

from __future__ import annotations

from app.analysis import periods
from app.analysis.measures import Context, aggregate, aggregate_by, as_float
from app.blocks.common import additive


def compute(ctx: Context, category: str, n: int = 5) -> dict:
    if ctx.rows.empty:
        return {"empty": True}
    n = max(1, min(n, 10))
    ranked = aggregate_by(ctx.rows, category, ctx.measure).dropna().sort_values(ascending=False)
    total = aggregate(ctx.rows, ctx.measure)

    latest = prev = None
    if ctx.date_col:
        latest, prev = ctx.latest_and_previous()

    def row(name, value, rank):
        out = {"name": str(name), "value": as_float(value), "rank": rank}
        if additive(ctx.measure) and total:
            out["share"] = float(value) / total * 100
        if latest is not None:
            sub = ctx.scoped[ctx.scoped[category] == name]
            ch = periods.change(ctx.value_in_period(latest, sub), ctx.value_in_period(prev, sub))
            out["change_pct"] = ch.pct
            out["change_reason"] = ch.reason
        return out

    items = list(ranked.items())
    if len(items) < 2 * n:
        n = (len(items) + 1) // 2  # few categories: split them, top half and bottom half, so both sides show
    top = [row(k, v, i + 1) for i, (k, v) in enumerate(items[:n])]
    rest = items[n:]
    bottom_src = rest[-n:] if len(rest) >= n else rest
    bottom = [row(k, v, len(items) - j) for j, (k, v) in enumerate(reversed(bottom_src))]
    return {
        "top": top,
        "bottom": bottom,
        "count": len(items),
        "change_label": f"vs {periods.label(prev, ctx.granularity)}" if prev is not None else None,
    }

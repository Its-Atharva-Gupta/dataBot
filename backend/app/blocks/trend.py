"""Trend: the measure per period, optionally split by a category (top 5 + Other)."""

from __future__ import annotations

from app.analysis import periods
from app.analysis.measures import Context, as_float
from app.blocks.common import additive, fold, top_names

MAX_SERIES = 5


def compute(ctx: Context, split: str | None = None) -> dict:
    g = ctx.granularity
    if ctx.rows.empty:
        return {"empty": True}
    total = ctx.period_values()
    points = [{"period": p.date().isoformat(), "label": periods.label(p, g), "short": periods.short_label(p, g),
               "value": as_float(v), "partial": ctx.partial(p)} for p, v in total.items()]
    out = {"granularity": g, "points": points, "series": None}
    if split:
        keep = top_names(ctx.rows, split, ctx.measure, MAX_SERIES)
        frame = ctx.rows.assign(**{split: fold(ctx.rows[split].astype("string"), keep)})
        if not additive(ctx.measure):
            frame = frame[frame[split] != "Other"]  # an "Other" average mixes unlike things
        wide = ctx.period_values(frame, by=split).reindex(total.index)
        if additive(ctx.measure):
            wide = wide.fillna(0.0)
        order = keep + (["Other"] if "Other" in wide.columns else [])
        out["series"] = [{"name": name, "values": [as_float(v) for v in wide[name].tolist()]}
                         for name in order if name in wide.columns]
    return out

"""Stacked bars: a category over time, or a category within another category. Additive measures only.
At most 5 series + Other, and on a category axis at most 8 bars + Other."""

from __future__ import annotations

import pandas as pd

from app.analysis import periods
from app.analysis.measures import Context, aggregate_by, as_float
from app.blocks.common import fold, top_names

MAX_SERIES = 5
MAX_X = 8
MAX_PERIODS = 24


def compute(ctx: Context, x: str, series: str, x_is_date: bool) -> dict:
    if ctx.rows.empty:
        return {"empty": True}
    keep = top_names(ctx.rows, series, ctx.measure, MAX_SERIES)
    frame = ctx.rows.assign(**{series: fold(ctx.rows[series].astype("string"), keep)})
    order = keep + (["Other"] if (frame[series] == "Other").any() else [])

    if x_is_date:
        wide = ctx.period_values(frame, by=series).fillna(0.0)
        wide = wide.tail(MAX_PERIODS)  # the most recent periods; the trend shows the full history
        g = ctx.granularity
        x_labels = [periods.short_label(p, g) for p in wide.index]
        x_full = [periods.label(p, g) for p in wide.index]
    else:
        x_keep = top_names(frame, x, ctx.measure, MAX_X)
        frame = frame.assign(**{x: fold(frame[x].astype("string"), x_keep)})
        x_order = x_keep + (["Other"] if (frame[x] == "Other").any() else [])
        wide = aggregate_by(frame, [x, series], ctx.measure).unstack(series).reindex(x_order).fillna(0.0)
        x_labels = x_full = x_order

    return {
        "x": x_labels,
        "x_full": x_full,
        "x_kind": "date" if x_is_date else "category",
        "series": [{"name": s, "values": [as_float(v) for v in wide[s].tolist()]} for s in order if s in wide.columns],
        "totals": [as_float(v) for v in wide.sum(axis=1).tolist()],
        "truncated": bool(x_is_date and len(ctx.period_values()) > MAX_PERIODS),
    }

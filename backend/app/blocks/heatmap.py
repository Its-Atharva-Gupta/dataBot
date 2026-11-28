"""Heatmap: the measure across two categories, or by weekday against hour (or week)."""

from __future__ import annotations

import pandas as pd

from app.analysis import periods
from app.analysis.measures import Context, aggregate_by, as_float
from app.blocks.common import top_names

MAX_SIDE = 12
MAX_WEEKS = 31
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def compute(ctx: Context, rows: str, cols: str | None, mode: str) -> dict:
    if ctx.rows.empty:
        return {"empty": True}
    df = ctx.rows
    if mode == "weekday_hour":
        frame = df.assign(_y=df[rows].dt.day_of_week, _x=df[rows].dt.hour)
        y_labels, x_labels = WEEKDAYS, [f"{h:02d}" for h in range(24)]
        y_keys, x_keys = list(range(7)), list(range(24))
    elif mode == "weekday_week":
        weeks = periods.bucket(df[rows], "week")
        recent = sorted(weeks.dropna().unique())[-MAX_WEEKS:]
        frame = df.assign(_y=df[rows].dt.day_of_week, _x=weeks)
        frame = frame[frame["_x"].isin(recent)]
        y_labels, y_keys = WEEKDAYS, list(range(7))
        x_keys = list(recent)
        x_labels = [periods.short_label(pd.Timestamp(w), "week") for w in recent]
    else:
        y_keys = top_names(df, rows, ctx.measure, MAX_SIDE)
        x_keys = top_names(df, cols, ctx.measure, MAX_SIDE)
        frame = df[df[rows].isin(y_keys) & df[cols].isin(x_keys)].assign(_y=df[rows], _x=df[cols])
        y_labels, x_labels = y_keys, x_keys

    grid = aggregate_by(frame, ["_y", "_x"], ctx.measure)
    cells = []
    for (y, x), v in grid.items():
        try:
            yi, xi = y_keys.index(y), x_keys.index(x)
        except ValueError:
            continue
        cells.append([xi, yi, as_float(v)])
    values = [c[2] for c in cells if c[2] is not None]
    return {"x": [str(v) for v in x_labels], "y": [str(v) for v in y_labels], "cells": cells,
            "min": min(values) if values else None, "max": max(values) if values else None, "mode": mode}

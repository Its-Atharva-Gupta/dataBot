"""Scatter: two number columns against each other, one point per row (sampled to 2,000), with a
correlation figure. Optional colour by a category with at most 3 values."""

from __future__ import annotations

import numpy as np

from app.analysis.measures import Context, as_float

MAX_POINTS = 2000
MAX_GROUPS = 3


def compute(ctx: Context, x: str, y: str, color: str | None = None) -> dict:
    cols = [x, y] + ([color] if color else [])
    df = ctx.rows[cols].dropna(subset=[x, y])
    if df.empty:
        return {"empty": True}
    total = len(df)
    if total > MAX_POINTS:
        df = df.sample(MAX_POINTS, random_state=0)
    groups = None
    xs, ys = df[x].astype(float).tolist(), df[y].astype(float).tolist()
    if color:
        groups = [str(v) for v in ctx.rows[color].value_counts().head(MAX_GROUPS).index]
        gi = [groups.index(str(c)) if str(c) in groups else None for c in df[color].tolist()]
        points = [[a, b, g] for a, b, g in zip(xs, ys, gi) if g is not None]
    else:
        points = [[a, b] for a, b in zip(xs, ys)]
    r = None
    if total >= 3:
        full = ctx.rows[[x, y]].dropna()
        if full[x].std() > 0 and full[y].std() > 0:
            r = as_float(np.corrcoef(full[x], full[y])[0, 1])
    return {"points": points, "groups": groups, "shown": len(points), "total": total, "r": r}

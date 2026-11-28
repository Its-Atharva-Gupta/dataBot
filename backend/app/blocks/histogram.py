"""Histogram: how the values of one number column are spread. Whole numbers with a small range
(ratings 1 to 5) get one bar per value; everything else gets Freedman–Diaconis bins, 8 to 30."""

from __future__ import annotations

import numpy as np

from app.analysis.measures import Context, as_float

MIN_BINS, MAX_BINS = 8, 30


def compute(ctx: Context, column: str) -> dict:
    v = ctx.rows[column].dropna().to_numpy(dtype=float)
    if len(v) == 0:
        return {"empty": True}
    lo, hi = float(v.min()), float(v.max())
    stats = {"count": int(len(v)), "min": lo, "max": hi, "median": as_float(np.median(v)), "mean": as_float(v.mean())}
    if np.all(v % 1 == 0) and hi - lo <= MAX_BINS:
        values = np.arange(lo, hi + 1)
        counts = [int((v == x).sum()) for x in values]
        bins = [{"from": float(x), "to": float(x), "label": f"{int(x)}", "count": c} for x, c in zip(values, counts)]
        return {"bins": bins, "discrete": True, "stats": stats}
    if hi == lo:
        return {"bins": [{"from": lo, "to": hi, "label": _num(lo), "count": int(len(v))}], "discrete": True, "stats": stats}
    q75, q25 = np.percentile(v, [75, 25])
    width = 2 * (q75 - q25) / np.cbrt(len(v)) if q75 > q25 else 0
    n = int(np.ceil((hi - lo) / width)) if width > 0 else MIN_BINS
    n = max(MIN_BINS, min(MAX_BINS, n))
    counts, edges = np.histogram(v, bins=_nice_edges(lo, hi, n))
    bins = [{"from": float(a), "to": float(b), "label": f"{_num(a)}–{_num(b)}", "count": int(c)}
            for a, b, c in zip(edges[:-1], edges[1:], counts)]
    return {"bins": bins, "discrete": False, "stats": stats}


def _nice_edges(lo: float, hi: float, n: int) -> np.ndarray:
    """Round bin widths to 1, 2, 2.5 or 5 times a power of ten, so labels read cleanly."""
    raw = (hi - lo) / n
    p = 10 ** np.floor(np.log10(raw))
    step = next(m * p for m in (1, 2, 2.5, 5, 10) if m * p >= raw)
    start = np.floor(lo / step) * step
    edges = np.arange(start, hi + step, step)
    if edges[-1] < hi:
        edges = np.append(edges, edges[-1] + step)
    return edges


def _num(x: float) -> str:
    return f"{x:,.0f}" if abs(x) >= 100 or float(x).is_integer() else f"{x:,.2f}".rstrip("0").rstrip(".")

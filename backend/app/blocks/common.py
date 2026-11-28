"""Shared pieces for blocks: top N + Other, shares, safe floats."""

from __future__ import annotations

import pandas as pd

from app.analysis.measures import Measure, aggregate, aggregate_by, as_float


def additive(m: Measure) -> bool:
    """Sums and counts can be added up, split into shares and stacked; averages can't."""
    return m.agg in ("sum", "count")


def top_with_other(rows: pd.DataFrame, col: str, m: Measure, n: int) -> tuple[list[dict], dict | None, float | None]:
    """Categories sorted by value, the top `n` kept and the rest folded into one "Other".
    "Other" is computed from its rows (an average of the rest, not an average of averages)."""
    values = aggregate_by(rows, col, m).dropna().sort_values(ascending=False)
    total = aggregate(rows, m)
    keep = values.head(n)
    items = [{"name": str(k), "value": as_float(v)} for k, v in keep.items()]
    other = None
    rest = values.index[n:]
    if len(rest):
        other_rows = rows[rows[col].isin(rest)]
        other = {"name": "Other", "value": aggregate(other_rows, m), "count": int(len(rest)),
                 "members": [str(x) for x in rest[:20]]}
    if additive(m) and total:
        for it in items + ([other] if other else []):
            it["share"] = (it["value"] or 0) / total * 100
    return items, other, total


def top_names(rows: pd.DataFrame, col: str, m: Measure, n: int) -> list[str]:
    """Names of the top `n` categories by the measure (by row count when the measure can't rank)."""
    ranking = aggregate_by(rows, col, m if additive(m) else Measure(None, "count"))
    return [str(x) for x in ranking.sort_values(ascending=False).head(n).index]


def fold(series: pd.Series, keep: list[str]) -> pd.Series:
    """Map values outside `keep` to "Other"."""
    return series.where(series.isin(keep), "Other")

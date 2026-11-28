"""The column profile: everything the AI planner is allowed to know about a file.

It holds calculated facts about each column (type, counts, ranges, the most common category
values). It never holds rows, and text columns contribute no values at all, since free text is
where personal details tend to live.
"""

from __future__ import annotations

import math

import pandas as pd

from app.analysis.periods import native_granularity
from app.detect import ColumnInfo, suggest_aggregation

TOP_VALUES = 10


def _num(x: float) -> float | int | None:
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return None
    x = float(x)
    if x.is_integer() and abs(x) < 1e15:
        return int(x)
    return float(f"{x:.6g}")


def build_profile(typed: pd.DataFrame, columns: list[ColumnInfo]) -> dict:
    cols = []
    for info in columns:
        s = typed[info.name]
        entry: dict = {
            "name": info.name,
            "type": info.type,
            "missing": int(s.isna().sum()),
            "distinct": int(s.nunique(dropna=True)),
        }
        if info.type == "number":
            v = s.dropna()
            entry.update({
                "min": _num(v.min()) if len(v) else None,
                "max": _num(v.max()) if len(v) else None,
                "mean": _num(v.mean()) if len(v) else None,
                "median": _num(v.median()) if len(v) else None,
                "sum": _num(v.sum()) if len(v) else None,
                "whole_numbers": bool(len(v) and (v % 1 == 0).all()),
                "has_negatives": bool((v < 0).any()),
                "unit": info.number_format.unit if info.number_format else None,
                "suggested_agg": suggest_aggregation(info.name),
            })
        elif info.type == "date":
            v = s.dropna()
            entry.update({
                "min": v.min().strftime("%Y-%m-%d") if len(v) else None,
                "max": v.max().strftime("%Y-%m-%d") if len(v) else None,
                "span_days": int((v.max() - v.min()).days) if len(v) else 0,
                "granularity": native_granularity(v) if len(v) else None,
                "has_time": bool(len(v) and ((v.dt.hour != 0) | (v.dt.minute != 0)).any()),
            })
        elif info.type == "category":
            counts = s.value_counts(dropna=True)
            entry.update({
                "top_values": [[str(k), int(c)] for k, c in counts.head(TOP_VALUES).items()],
                "rows_in_other_values": int(counts.iloc[TOP_VALUES:].sum()),
            })
        cols.append(entry)
    return {"rows": int(len(typed)), "columns": cols}

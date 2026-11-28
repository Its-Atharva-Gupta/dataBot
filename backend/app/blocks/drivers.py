"""What moved the headline change: for each important category column, the value whose measure
changed most between the previous period and the latest one ("North, down 16,667 on Feb 2025").

Computed with the KPI change rather than by a chart, so the summary can say what drove the change
whatever charts the planner picked. Same periods, same filters and same rules as the KPI change."""

from __future__ import annotations

import pandas as pd

from app.analysis import periods
from app.analysis.measures import Context, aggregate_by

MAX_COLUMNS = 3


def compute(ctx: Context, columns: list[str]) -> list[dict]:
    if not ctx.date_col or ctx.rows.empty:
        return []
    latest, prev = ctx.latest_and_previous()
    # No previous period inside the data means the KPI change has nothing to explain.
    if latest is None or ctx.value_in_period(prev) is None:
        return []
    buckets = periods.bucket(ctx.scoped[ctx.date_col], ctx.granularity)
    now_rows, before_rows = ctx.scoped[buckets == latest], ctx.scoped[buckets == prev]
    out = []
    for col in columns[:MAX_COLUMNS]:
        if col not in ctx.scoped.columns or col == ctx.date_col:
            continue
        now = aggregate_by(now_rows, col, ctx.measure)
        before = aggregate_by(before_rows, col, ctx.measure)
        names = now.index.union(before.index)
        if len(names) < 2:  # filtered to one value, so there is nothing to compare
            continue
        both = pd.DataFrame({"now": now.reindex(names), "before": before.reindex(names)})
        if ctx.measure.agg != "mean":
            both = both.fillna(0.0)  # no rows in a period that has data elsewhere: nothing was sold
        both = both.dropna()
        both["diff"] = both["now"] - both["before"]
        both = both[both["diff"] != 0]
        if both.empty:
            continue
        name = both["diff"].abs().idxmax()
        row = both.loc[name]
        ch = periods.change(float(row["now"]), float(row["before"]))
        out.append({
            "column": col,
            "name": str(name),
            "latest": ch.latest,
            "previous": ch.previous,
            "diff": ch.abs,
            "pct": ch.pct,
            "latest_label": periods.label(latest, ctx.granularity),
            "previous_label": periods.label(prev, ctx.granularity),
        })
    # Largest move first, so "the biggest move" is the biggest across all the columns checked.
    out.sort(key=lambda d: abs(d["diff"]), reverse=True)
    return out

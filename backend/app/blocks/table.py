"""Table: the measure aggregated by one category (up to 50 rows), optionally pivoted by a second
category (up to 8 columns + Other). Rows are never listed one by one."""

from __future__ import annotations

from app.analysis.measures import Context, aggregate, aggregate_by, as_float
from app.blocks.common import additive, fold, top_names

MAX_ROWS = 50
MAX_COLS = 8


def compute(ctx: Context, rows: str, cols: str | None = None) -> dict:
    if ctx.rows.empty:
        return {"empty": True}
    m = ctx.measure
    totals = aggregate_by(ctx.rows, rows, m).dropna().sort_values(ascending=False)
    shown = totals.head(MAX_ROWS)
    if not cols:
        return {"columns": [rows, m.name], "rows": [[str(k), as_float(v)] for k, v in shown.items()],
                "total_rows": int(len(totals)), "grand_total": aggregate(ctx.rows, m) if additive(m) else None}
    keep = top_names(ctx.rows, cols, m, MAX_COLS)
    frame = ctx.rows.assign(**{cols: fold(ctx.rows[cols].astype("string"), keep)})
    if not additive(m):
        frame = frame[frame[cols] != "Other"]
    order = keep + (["Other"] if (frame[cols] == "Other").any() else [])
    wide = aggregate_by(frame, [rows, cols], m).unstack(cols).reindex(shown.index)
    header = [rows] + [c for c in order if c in wide.columns] + ([f"All {cols}"] if additive(m) else [])
    body = []
    for k in shown.index:
        line = [str(k)] + [as_float(wide.at[k, c]) for c in order if c in wide.columns]
        if additive(m):
            line.append(as_float(shown[k]))
        body.append(line)
    return {"columns": header, "rows": body, "total_rows": int(len(totals))}

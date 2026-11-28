"""Bar: categories sorted by the measure, top 10 + Other. Also the data behind the donut."""

from __future__ import annotations

from app.analysis.measures import Context
from app.blocks.common import top_with_other

MAX_DONUT = 5


def compute(ctx: Context, category: str, top: int = 10) -> dict:
    if ctx.rows.empty:
        return {"empty": True}
    top = max(3, min(top, 10))
    items, other, total = top_with_other(ctx.rows, category, ctx.measure, top)
    return {"items": items, "other": other, "total": total, "categories": len(items) + (other["count"] if other else 0)}


def compute_donut(ctx: Context, category: str) -> dict:
    if ctx.rows.empty:
        return {"empty": True}
    items, other, total = top_with_other(ctx.rows, category, ctx.measure, MAX_DONUT)
    return {"items": items + ([other] if other else []), "total": total}

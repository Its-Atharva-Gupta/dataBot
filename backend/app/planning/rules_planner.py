"""The no-AI planner. Builds a sensible dashboard from the column profile alone: KPIs, a trend if there
is a date, a top-10 bar, a breakdown and the performers. Used when the AI is off, slow, failing or
over its daily cap, so a dashboard always appears."""

from __future__ import annotations

import re

from app.detect import suggest_aggregation
from app.planning.spec import (Bar, DashboardSpec, Histogram, KpiRow, MeasureSpec, Performers, Stacked, Table,
                               Trend)
from app.planning.validate import PlanContext, default_measure_column, validate

_GOOD_CATEGORY = re.compile(r"(region|category|product|source|channel|segment|team|department|store|country|city|type|status|priority|plan)", re.I)


def ranked_categories(pc: PlanContext) -> list[str]:
    """Categories worth grouping by: 2 to 50 values, named-like-a-grouping first, then 3 to 15 values."""
    cats = [n for n in pc.of("category") if 2 <= pc.distinct(n) <= 50]
    return sorted(cats, key=lambda n: (not _GOOD_CATEGORY.search(n), not (3 <= pc.distinct(n) <= 15), -pc.distinct(n)))


def plan(profile: dict) -> DashboardSpec:
    pc = PlanContext(profile)
    col = default_measure_column(pc)
    measure = MeasureSpec(column=col, agg=suggest_aggregation(col)) if col else MeasureSpec(agg="count")
    dates = pc.of("date")
    date = max(dates, key=pc.distinct) if dates else None
    cats = ranked_categories(pc)

    blocks: list = [KpiRow()]
    if date:
        blocks.append(Trend(date=date, size="full"))
    if cats:
        blocks.append(Bar(category=cats[0], size="half"))
        if len(cats) > 1:
            if date and measure.agg != "mean":
                blocks.append(Stacked(x=date, series=cats[1], size="half"))
            elif measure.agg != "mean":
                blocks.append(Stacked(x=cats[0], series=cats[1], size="half"))
            else:
                blocks.append(Table(rows=cats[0], cols=cats[1], size="half"))
        else:
            blocks.append(Histogram(column=col, size="half") if col else Table(rows=cats[0], size="half"))
        blocks.append(Performers(category=cats[1] if len(cats) > 1 else cats[0], size="full"))
    elif col:
        blocks.append(Histogram(column=col, size="full"))

    raw = {"title": "", "measure": measure.model_dump(), "date": date, "filters": cats[:3],
           "blocks": [b.model_dump() for b in blocks]}
    return validate(raw, pc, planner="rules")

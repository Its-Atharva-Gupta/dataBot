"""The block catalogue: what each block needs, and one entry point that computes any block.

DESCRIPTIONS is also what the AI planner is told about the menu, so the prompt and the code can't
drift apart."""

from __future__ import annotations

import pandas as pd

from app.analysis.filters import Filters, build_context
from app.analysis.measures import Measure
from app.analysis.periods import Granularity
from app.blocks import bar, drivers, heatmap, histogram, kpi, performers, scatter, stacked, table, trend
from app.detect import better_direction
from app.planning.spec import MeasureSpec

DESCRIPTIONS: dict[str, str] = {
    "kpi_row": "Headline figures for the main measure. Always first. Choose 2-4 of: total, average, latest, change, count, max, min. "
               "'latest' and 'change' need the date column; 'total' only for sum or count measures.",
    "trend": "Line of the measure per period. Needs the date column. Optional 'split' by a category (top 5 + Other). Size full or two-thirds.",
    "bar": "Categories sorted by the measure, top 10 + Other. Needs 'category'.",
    "stacked": "Stacked bars: 'x' is the date column (category over time) or a category (category within category); 'series' is a category. "
               "Sum or count measures only.",
    "histogram": "Spread of one number column ('column'): how many rows fall in each range.",
    "donut": "Parts of a whole for a category with 2-5 values. Sum or count measures only.",
    "heatmap": "Measure on a grid. mode 'categories' needs 'rows' and 'cols' categories (up to 12 each); "
               "mode 'weekday_hour' (needs times) or 'weekday_week' takes the date column as 'rows'.",
    "scatter": "Two number columns 'x' and 'y' against each other, one point per row. Optional 'color' category with up to 3 values.",
    "performers": "Top 5 and bottom 5 of a 'category' by the measure, with share and change vs the previous period.",
    "table": "Measure aggregated by 'rows' category, optionally pivoted by a 'cols' category.",
}


def to_measure(m: MeasureSpec) -> Measure:
    return Measure(m.column if m.agg != "count" else None, m.agg)


def block_date(block, dashboard_date: str | None) -> str | None:
    """Which date column a block's time logic uses."""
    t = block.type
    if t == "trend":
        return block.date
    if t == "heatmap" and block.mode != "categories":
        return block.rows
    if t == "stacked" and block.x == dashboard_date:
        return block.x
    return dashboard_date


def compute_block(block, typed: pd.DataFrame, measure: MeasureSpec, date_col: str | None, filters: Filters,
                  units: dict[str, str | None], granularity: Granularity | None = None,
                  driver_columns: list[str] | None = None) -> dict:
    """driver_columns: the category columns to explain the KPI change with (the plan's filters)."""
    m = to_measure(block.measure or measure)
    dcol = block_date(block, date_col)
    ctx = build_context(typed, m, dcol, filters, granularity)
    unit = units.get(m.column) if m.column and m.agg != "count" else None
    t = block.type
    if t == "kpi_row":
        data = {"kpis": kpi.compute(ctx, block.kpis, unit)}
        if "change" in block.kpis and driver_columns:
            data["drivers"] = drivers.compute(ctx, driver_columns)
    elif t == "trend":
        data = trend.compute(ctx, block.split)
    elif t == "bar":
        data = bar.compute(ctx, block.category, block.top)
    elif t == "donut":
        data = bar.compute_donut(ctx, block.category)
    elif t == "stacked":
        data = stacked.compute(ctx, block.x, block.series, x_is_date=(block.x == dcol))
    elif t == "histogram":
        data = histogram.compute(ctx, block.column)
        unit = units.get(block.column)
    elif t == "heatmap":
        data = heatmap.compute(ctx, block.rows, block.cols, block.mode)
    elif t == "scatter":
        data = scatter.compute(ctx, block.x, block.y, block.color)
        unit = None
    elif t == "performers":
        data = performers.compute(ctx, block.category, block.n)
    elif t == "table":
        data = table.compute(ctx, block.rows, block.cols)
    else:  # pragma: no cover - the spec union makes this unreachable
        raise ValueError(f"unknown block {t}")
    data["measure"] = {"column": m.column, "agg": m.agg, "name": m.name, "describe": m.describe(), "unit": unit,
                       "better": better_direction(m.column) if m.agg != "count" else "up"}
    data["row_count"] = int(len(ctx.rows))  # not "rows": the table block uses that key for its rows
    return data

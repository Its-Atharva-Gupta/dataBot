"""Filters: a date range plus category value lists. Applied the same way to every block."""

from __future__ import annotations

from datetime import date

import pandas as pd
from pydantic import BaseModel, Field

from app.analysis import periods
from app.analysis.measures import Context, Measure


class Filters(BaseModel):
    date_from: date | None = None
    date_to: date | None = None
    categories: dict[str, list[str]] = Field(default_factory=dict)

    def is_empty(self) -> bool:
        return self.date_from is None and self.date_to is None and not any(self.categories.values())


def build_context(typed: pd.DataFrame, measure: Measure, date_col: str | None, filters: Filters,
                  granularity: periods.Granularity | None = None) -> Context:
    """Apply filters and set up the time context. Category filters narrow everything; the date range
    narrows the rows shown, but the period before the range stays available for comparisons."""
    scoped = typed
    for col, values in filters.categories.items():
        if values and col in scoped.columns:
            scoped = scoped[scoped[col].isin(values)]

    rows = scoped
    ctx_kwargs: dict = {}
    if date_col and date_col in typed.columns:
        d_from, d_to = filters.date_from, filters.date_to
        if d_from and d_to and d_from > d_to:
            d_from, d_to = d_to, d_from  # From after To: swap rather than show nothing
        dates = rows[date_col]
        if d_from:
            rows = rows[dates >= pd.Timestamp(d_from)]
        if d_to:
            rows = rows[rows[date_col] < pd.Timestamp(d_to) + pd.Timedelta(days=1)]
        all_dates = typed[date_col].dropna()
        ctx_kwargs = dict(
            date_col=date_col,
            native=periods.native_granularity(all_dates),
            granularity=granularity or periods.choose_granularity(rows[date_col].dropna() if len(rows) else all_dates),
            data_first=all_dates.min(),
            data_last=all_dates.max(),
            range_end=pd.Timestamp(d_to) if d_to else None,
        )
        if periods.ORDER.index(ctx_kwargs["granularity"]) < periods.ORDER.index(ctx_kwargs["native"]):
            ctx_kwargs["granularity"] = ctx_kwargs["native"]  # never finer than the data itself
    return Context(rows=rows, scoped=scoped, measure=measure, **ctx_kwargs)


def filter_options(typed: pd.DataFrame, columns: list[str], date_col: str | None) -> dict:
    """Values for the filter dropdowns and the date bounds."""
    out: dict = {"categories": {}}
    for col in columns:
        if col in typed.columns:
            counts = typed[col].value_counts(dropna=True)
            out["categories"][col] = [str(v) for v in counts.index.tolist()]
    if date_col and date_col in typed.columns:
        d = typed[date_col].dropna()
        out["date_min"] = d.min().date().isoformat() if len(d) else None
        out["date_max"] = d.max().date().isoformat() if len(d) else None
    return out

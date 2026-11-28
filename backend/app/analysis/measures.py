"""The main measure (which number column, and how to combine it) and the context every block
computes against: the typed data after filters, plus the time setup."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd

from app.analysis import periods
from app.analysis.periods import Granularity

Agg = Literal["sum", "mean", "count"]
AGG_WORD = {"sum": "Total", "mean": "Average", "count": "Number of rows"}


@dataclass(frozen=True)
class Measure:
    column: str | None  # None only for agg == "count"
    agg: Agg

    @property
    def name(self) -> str:
        if self.agg == "count":
            return "Rows"
        return self.column or "Value"

    def describe(self) -> str:
        """Plain words for formulas: 'Sum of Sales', 'Average of resolution_hours', 'Count of rows'."""
        if self.agg == "count":
            return "Count of rows"
        return f"{'Sum' if self.agg == 'sum' else 'Average'} of {self.column}"


def aggregate(df: pd.DataFrame, m: Measure) -> float | None:
    """One number for a set of rows. Empty sets give None, not zero, except counts."""
    if m.agg == "count":
        return float(len(df))
    v = df[m.column].dropna()
    if v.empty:
        return None
    return float(v.sum() if m.agg == "sum" else v.mean())


def aggregate_by(df: pd.DataFrame, keys: str | list[str], m: Measure) -> pd.Series:
    g = df.groupby(keys, observed=True, dropna=True)
    if m.agg == "count":
        return g.size().astype(float)
    if m.agg == "sum":
        return g[m.column].sum(min_count=1).astype(float)
    return g[m.column].mean().astype(float)


@dataclass
class Context:
    """What a block needs: rows after all filters, rows with only category filters (used to find
    the period before the selected range), and the time setup."""
    rows: pd.DataFrame
    scoped: pd.DataFrame
    measure: Measure
    date_col: str | None = None
    granularity: Granularity | None = None
    native: Granularity | None = None
    data_first: pd.Timestamp | None = None
    data_last: pd.Timestamp | None = None
    range_end: pd.Timestamp | None = None

    def period_values(self, frame: pd.DataFrame | None = None, by: str | None = None) -> pd.Series | pd.DataFrame:
        """Measure per period over `frame` (default: filtered rows). Gaps are 0 for sums and
        counts (no rows means nothing happened) and missing for averages."""
        frame = self.rows if frame is None else frame
        assert self.date_col and self.granularity
        f = frame.assign(_p=periods.bucket(frame[self.date_col], self.granularity)).dropna(subset=["_p"])
        keys = ["_p", by] if by else "_p"
        values = aggregate_by(f, keys, self.measure)
        if by:
            values = values.unstack(by)
        if len(values) == 0:
            return values
        full = _period_index(values.index.min(), values.index.max(), self.granularity)
        values = values.reindex(full)
        if self.measure.agg != "mean":
            values = values.fillna(0.0)
        return values

    def latest_and_previous(self) -> tuple[pd.Timestamp | None, pd.Timestamp | None]:
        """The last period in the selected range, and the one before it. The previous period may lie
        before the selected range: comparing September with August still makes sense when only
        September is selected."""
        if not self.date_col or self.rows.empty:
            return None, None
        latest = periods.bucket(self.rows[self.date_col].dropna(), self.granularity).max()
        if pd.isna(latest):
            return None, None
        prev = _step(latest, self.granularity, -1)
        return latest, prev

    def value_in_period(self, start: pd.Timestamp | None, frame: pd.DataFrame | None = None) -> float | None:
        if start is None:
            return None
        frame = self.scoped if frame is None else frame
        b = periods.bucket(frame[self.date_col], self.granularity)
        sub = frame[b == start]
        if sub.empty and self.measure.agg != "mean":
            # A period inside the data's span with no rows really is zero; outside the span it's unknown.
            if self.data_first is not None and self.data_first <= periods.period_end(start, self.granularity) and start <= self.data_last:
                return 0.0
            return None
        return aggregate(sub, self.measure)

    def partial(self, start: pd.Timestamp) -> bool:
        return periods.is_partial(start, self.granularity, self.data_first, self.data_last, self.native)


def _step(start: pd.Timestamp, g: Granularity, n: int) -> pd.Timestamp:
    if g == "day":
        return start + pd.Timedelta(days=n)
    if g == "week":
        return start + pd.Timedelta(weeks=n)
    months = {"month": 1, "quarter": 3, "year": 12}[g] * n
    return (start + pd.DateOffset(months=months)).normalize()


def _period_index(first: pd.Timestamp, last: pd.Timestamp, g: Granularity) -> pd.DatetimeIndex:
    out = [first]
    while out[-1] < last:
        out.append(_step(out[-1], g, 1))
    return pd.DatetimeIndex(out)


def as_float(x) -> float | None:
    if x is None:
        return None
    x = float(x)
    return None if np.isnan(x) else x

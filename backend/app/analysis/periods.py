"""Time periods: how fine the data is, which granularity to chart, bucketing, partial periods,
and period-over-period change."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd

Granularity = Literal["day", "week", "month", "quarter", "year"]
ORDER: list[Granularity] = ["day", "week", "month", "quarter", "year"]
MAX_PERIODS = 60


def native_granularity(dates: pd.Series) -> Granularity:
    """The finest step the data actually has, from the median gap between distinct dates."""
    d = pd.Series(pd.to_datetime(dates.dropna()).dt.normalize().unique()).sort_values()
    if len(d) < 2:
        return "day"
    gap = d.diff().dropna().dt.days.median()
    if gap <= 1.5:
        return "day"
    if gap <= 8:
        return "week"
    if gap <= 32:
        return "month"
    if gap <= 95:
        return "quarter"
    return "year"


def bucket(dates: pd.Series, g: Granularity) -> pd.Series:
    """Start of the period each date falls in. Weeks start on Monday."""
    d = pd.to_datetime(dates).dt.normalize()
    if g == "day":
        return d
    if g == "week":
        return d - pd.to_timedelta(d.dt.day_of_week, unit="D")
    freq = {"month": "M", "quarter": "Q", "year": "Y"}[g]
    return d.dt.to_period(freq).dt.start_time


def period_end(start: pd.Timestamp, g: Granularity) -> pd.Timestamp:
    """Last day of the period that starts at `start`."""
    if g == "day":
        return start
    if g == "week":
        return start + pd.Timedelta(days=6)
    freq = {"month": "M", "quarter": "Q", "year": "Y"}[g]
    return start.to_period(freq).end_time.normalize()


def count_periods(dates: pd.Series, g: Granularity) -> int:
    return int(bucket(dates.dropna(), g).nunique())


def choose_granularity(dates: pd.Series, override: Granularity | None = None) -> Granularity:
    """The finest granularity no finer than the data that gives at most MAX_PERIODS points."""
    native = native_granularity(dates)
    allowed = ORDER[ORDER.index(native):]
    if override in allowed:
        return override  # type: ignore[return-value]
    for g in allowed:
        if count_periods(dates, g) <= MAX_PERIODS:
            return g
    return "year"


def label(start: pd.Timestamp, g: Granularity) -> str:
    if g == "day":
        return f"{start.day} {start.strftime('%b %Y')}"
    if g == "week":
        return f"Week of {start.day} {start.strftime('%b %Y')}"
    if g == "month":
        return start.strftime("%b %Y")
    if g == "quarter":
        return f"Q{start.quarter} {start.year}"
    return str(start.year)


def short_label(start: pd.Timestamp, g: Granularity) -> str:
    """Compact axis label."""
    if g == "day" or g == "week":
        return f"{start.day} {start.strftime('%b')}"
    if g == "month":
        return start.strftime("%b %y")
    if g == "quarter":
        return f"Q{start.quarter} {start.strftime('%y')}"
    return str(start.year)


def is_partial(start: pd.Timestamp, g: Granularity, data_first: pd.Timestamp, data_last: pd.Timestamp,
               native: Granularity) -> bool:
    """A period is partial when the data is finer than the period and stops (or starts) inside it.
    Monthly data dated the 1st is not a 'partial month'; daily data ending on the 14th is."""
    if ORDER.index(native) >= ORDER.index(g):
        return False
    end = period_end(start, g)
    return bool(data_last.normalize() < end or data_first.normalize() > start)


@dataclass
class Change:
    latest: float | None
    previous: float | None
    abs: float | None
    pct: float | None
    reason: str | None = None  # why pct is missing: "no_previous", "previous_zero", "no_latest"

    @property
    def direction(self) -> Literal["up", "down", "flat"] | None:
        if self.abs is None:
            return None
        return "up" if self.abs > 0 else "down" if self.abs < 0 else "flat"


def change(latest: float | None, previous: float | None) -> Change:
    """Period-over-period change. A zero or missing previous value gives no percentage, never a
    made-up one; the reason says why."""
    if latest is None or _nan(latest):
        return Change(None, _clean(previous), None, None, "no_latest")
    if previous is None or _nan(previous):
        return Change(float(latest), None, None, None, "no_previous")
    diff = float(latest) - float(previous)
    if previous == 0:
        return Change(float(latest), 0.0, diff, None, "previous_zero")
    return Change(float(latest), float(previous), diff, diff / abs(float(previous)) * 100.0)


def _nan(x) -> bool:
    return isinstance(x, float) and np.isnan(x)


def _clean(x):
    return None if x is None or _nan(x) else float(x)

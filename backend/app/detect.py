"""Column type detection: date, number, category or text.

Checked in that order on the non-empty values of each column. Every decision carries a confidence,
three example values and a one-line reason, so the review screen can show why a type was picked and
the visitor can correct it.
"""

from __future__ import annotations

import re
import warnings
from dataclasses import asdict, dataclass, field
from typing import Literal

import numpy as np
import pandas as pd

ColumnType = Literal["date", "number", "category", "text"]

DATE_SHARE = 0.90        # share of values that must parse as dates
NUMBER_SHARE = 0.95      # share of values that must parse as numbers
CATEGORY_MAX = 50        # at most this many distinct values is always a category...
CATEGORY_RATIO = 0.20    # ...or distinct values at most 20% of rows,
CATEGORY_CAP = 1000      # ...but never more than this many
SAMPLE_SIZE = 5000       # values used to decide a column's type

DATE_FORMATS = [
    "%Y-%m-%d", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%SZ",
    "%Y/%m/%d", "%d/%m/%Y", "%m/%d/%Y", "%d/%m/%Y %H:%M", "%m/%d/%Y %H:%M", "%d-%m-%Y", "%d.%m.%Y",
    "%d/%m/%y", "%m/%d/%y", "%Y-%m", "%Y/%m", "%b %Y", "%B %Y", "%b-%Y", "%b-%y", "%b %y",
    "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%d-%b-%Y", "%d-%b-%y",
]
CURRENCY = "$€£₹¥"
# 1,234,567.89 / 1234.5 / .5, plus Indian lakh grouping 1,20,000 and 12,34,567
_NUM_US = re.compile(r"^[+-]?\d{1,3}(,\d{3})+(\.\d+)?$|^[+-]?\d{1,2}(,\d{2})+,\d{3}(\.\d+)?$|^[+-]?\d+(\.\d+)?$|^[+-]?\.\d+$")
_NUM_EU = re.compile(r"^[+-]?\d{1,3}(\.\d{3})+(,\d+)?$|^[+-]?\d+,\d+$")
_ID_NAME = re.compile(r"(^|[\s_\-])(id|no|number|code|ref)$|^id[\s_\-]|^(zip|postal|postcode|phone|mobile)", re.I)
_YEAR_NAME = re.compile(r"(^|[\s_\-])(year|yr|fy)$|^year", re.I)
_MEAN_NAME = re.compile(r"(hour|minute|second|duration|time|rate|ratio|score|rating|percent|pct|%|avg|average|mean|price|age|temperature)", re.I)


@dataclass
class NumberFormat:
    decimal: Literal[".", ","] = "."
    unit: str | None = None          # "%" or a currency symbol, when the values carry one


@dataclass
class ColumnInfo:
    name: str
    type: ColumnType
    confidence: float
    examples: list[str]
    reason: str
    missing: int = 0
    distinct: int = 0
    date_format: str | None = None   # None means native datetimes (Excel) or a year column
    number_format: NumberFormat | None = None
    detected_type: ColumnType | None = None  # what detection picked, kept when the visitor overrides
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


# --- number parsing ------------------------------------------------------------------------

def _clean_number_text(s: pd.Series) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Strip currency, %, spaces and (negatives). Returns cleaned text, negative mask, and the
    symbol found per value."""
    t = s.astype(str).str.strip()
    neg = t.str.match(r"^\(.*\)$")
    t = t.str.replace(r"^\((.*)\)$", r"\1", regex=True)
    sym = t.str.extract(f"([{CURRENCY}%])", expand=False)
    t = t.str.replace(f"[{CURRENCY}%\\s ]", "", regex=True)
    t = t.str.replace(r"^(USD|EUR|GBP|INR|Rs\.?)", "", regex=True, case=False)
    return t, neg, sym


def parse_numbers(s: pd.Series) -> tuple[pd.Series, float, NumberFormat]:
    """Parse a text column as numbers. Returns floats (NaN where unreadable), the share of
    non-empty values that parsed, and the format found."""
    values = s.dropna()
    if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
        return s.astype(float), 1.0 if len(values) else 0.0, NumberFormat()
    if values.empty:
        return pd.Series(np.nan, index=s.index), 0.0, NumberFormat()

    text, neg, sym = _clean_number_text(values)
    us_share = text.str.match(_NUM_US).mean()
    eu_share = text.str.match(_NUM_EU).mean()
    # "1,200" is ambiguous; a European file shows itself through "1.200,50" or "12,5".
    decimal = "," if eu_share > us_share else "."
    if decimal == ",":
        normal = text.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
        ok = text.str.match(_NUM_EU) | text.str.match(r"^[+-]?\d+$")
    else:
        normal = text.str.replace(",", "", regex=False)
        ok = text.str.match(_NUM_US)
    parsed = pd.to_numeric(normal.where(ok), errors="coerce")
    parsed = parsed.where(~neg, -parsed)
    share = float(parsed.notna().mean())

    symbols = sym[parsed.notna()].dropna()
    unit = symbols.mode().iloc[0] if not symbols.empty and len(symbols) >= 0.5 * parsed.notna().sum() else None
    out = pd.Series(np.nan, index=s.index, dtype=float)
    out.loc[parsed.index] = parsed.astype(float)
    return out, share, NumberFormat(decimal=decimal, unit=unit)


# --- date parsing --------------------------------------------------------------------------

def parse_dates(s: pd.Series, fmt: str | None = None) -> tuple[pd.Series, float, str | None, list[str]]:
    """Parse a column as dates with one consistent format. Returns datetimes, the share that
    parsed, the format used and any notes."""
    values = s.dropna()
    if pd.api.types.is_datetime64_any_dtype(s):
        return s, 1.0 if len(values) else 0.0, None, []
    if values.empty:
        return pd.Series(pd.NaT, index=s.index), 0.0, None, []
    text = values.astype(str).str.strip()
    candidates = [fmt] if fmt else DATE_FORMATS
    best_fmt, best_share, best = None, 0.0, None
    probe = text if len(text) <= 2000 else text.sample(2000, random_state=0)
    for f in candidates:
        share = pd.to_datetime(probe, format=f, errors="coerce").notna().mean()
        if share > best_share + 1e-9:
            best_fmt, best_share = f, share
    notes: list[str] = []
    if best_fmt is None:
        return pd.Series(pd.NaT, index=s.index), 0.0, None, notes
    # Day-first and month-first both fit when every day is 12 or less: say which reading we used.
    pair = {"%d/%m/%Y": "%m/%d/%Y", "%d/%m/%y": "%m/%d/%y", "%d/%m/%Y %H:%M": "%m/%d/%Y %H:%M"}
    if best_fmt in pair and pd.to_datetime(probe, format=pair[best_fmt], errors="coerce").notna().mean() >= best_share:
        notes.append("Dates could be day/month or month/day; read as day/month/year.")
    best = pd.to_datetime(text, format=best_fmt, errors="coerce")
    out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    out.loc[best.index] = best
    return out, float(best.notna().mean()), best_fmt, notes


def _is_year_column(name: str, numbers: pd.Series) -> bool:
    v = numbers.dropna()
    return bool(_YEAR_NAME.search(name)) and len(v) > 0 and (v % 1 == 0).all() and v.between(1900, 2100).all()


# --- detection -----------------------------------------------------------------------------

def _examples(s: pd.Series) -> list[str]:
    out: list[str] = []
    for v in s.dropna().unique()[:3]:
        if isinstance(v, pd.Timestamp):
            out.append(v.strftime("%Y-%m-%d %H:%M") if (v.hour or v.minute) else v.strftime("%Y-%m-%d"))
        elif isinstance(v, float) and v.is_integer():
            out.append(str(int(v)))
        else:
            out.append(str(v)[:40])
    return out


def detect_column(name: str, s: pd.Series) -> ColumnInfo:
    n = int(s.notna().sum())
    base = dict(name=name, examples=_examples(s), missing=int(s.isna().sum()), distinct=int(s.nunique(dropna=True)))
    if n == 0:
        return ColumnInfo(type="text", confidence=0.0, reason="Every cell is empty.", **base)

    is_text = not pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_datetime64_any_dtype(s)

    # 1. date: native datetimes, or text where one format fits at least 90% of values
    if pd.api.types.is_datetime64_any_dtype(s):
        return ColumnInfo(type="date", confidence=1.0, reason="Stored as dates in the file.", **base)
    # Types are decided on a fixed sample, so a 50,000-row file detects as fast as a small one.
    # Counts (distinct, missing) and ID uniqueness still use the whole column.
    probe = s.dropna()
    if len(probe) > SAMPLE_SIZE:
        probe = probe.sample(SAMPLE_SIZE, random_state=0)
    numbers, share, nfmt = parse_numbers(probe)

    if is_text and share < NUMBER_SHARE:
        _, dshare, fmt, notes = parse_dates(probe)
        if dshare >= DATE_SHARE:
            return ColumnInfo(type="date", confidence=round(dshare, 3), date_format=fmt, notes=notes,
                              reason=f"{dshare:.0%} of values read as dates ({fmt}).", **base)

    # 2. number (with the ID and year exceptions)
    if share >= NUMBER_SHARE:
        if _ID_NAME.search(name):
            numbers = parse_numbers(s)[0]
        v = numbers.dropna()
        if _is_year_column(name, numbers):
            return ColumnInfo(type="date", confidence=0.9, reason="Whole numbers between 1900 and 2100 in a column named like a year.", **base)
        if _ID_NAME.search(name) and (v % 1 == 0).all() and v.is_unique:
            return ColumnInfo(type="text", confidence=0.9, reason="Unique whole numbers in a column named like an ID, so not something to add up.", **base)
        if _ID_NAME.search(name) and name.lower().startswith(("zip", "postal", "postcode", "phone", "mobile")):
            return ColumnInfo(type="text", confidence=0.9, reason="Looks like codes or phone numbers, not amounts.", **base)
        unit = f" (values carry {nfmt.unit})" if nfmt.unit else ""
        return ColumnInfo(type="number", confidence=round(share, 3), number_format=nfmt,
                          reason=f"{share:.0%} of values read as numbers{unit}.", **base)

    # 3. category vs 4. text
    distinct = base["distinct"]
    limit = min(CATEGORY_CAP, max(CATEGORY_MAX, int(CATEGORY_RATIO * n)))
    if distinct <= limit and not (distinct == n and n > CATEGORY_MAX):
        conf = 1.0 if distinct <= CATEGORY_MAX else round(1 - distinct / max(n, 1), 3)
        return ColumnInfo(type="category", confidence=conf, reason=f"{distinct} distinct values across {n:,} rows.", **base)
    return ColumnInfo(type="text", confidence=round(min(1.0, distinct / max(n, 1)), 3),
                      reason=f"{distinct:,} distinct values, too many to group by.", **base)


def detect(df: pd.DataFrame) -> list[ColumnInfo]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)  # pandas warns while probing date formats
        return [detect_column(c, df[c]) for c in df.columns]


# --- conversion ----------------------------------------------------------------------------

def convert(df: pd.DataFrame, columns: list[ColumnInfo]) -> pd.DataFrame:
    """Build the typed frame the analysis uses: dates as datetime64, numbers as float, categories
    and text as strings. Values that can't be read become missing, and the column notes say how many."""
    out = pd.DataFrame(index=df.index)
    for info in columns:
        s = df[info.name]
        before = int(s.notna().sum())
        if info.type == "date":
            if _is_year_column(info.name, parse_numbers(s)[0]) and not pd.api.types.is_datetime64_any_dtype(s):
                years = parse_numbers(s)[0]
                col = pd.to_datetime(years.dropna().astype(int).astype(str), format="%Y").reindex(s.index)
            else:
                col = parse_dates(s, info.date_format)[0]
            col = pd.to_datetime(col)
        elif info.type == "number":
            col = parse_numbers(s)[0]
        else:
            col = s.map(lambda v: _as_label(v), na_action="ignore").astype("string")
        lost = before - int(col.notna().sum())
        info.notes = [n for n in info.notes if "couldn't be read" not in n]
        if lost:
            info.notes.append(f"{lost:,} value{'s' if lost != 1 else ''} couldn't be read as {'dates' if info.type == 'date' else 'numbers'} and {'are' if lost != 1 else 'is'} left out.")
        out[info.name] = col
    return out


def _as_label(v) -> str:
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d")
    return str(v)


def apply_overrides(df: pd.DataFrame, columns: list[ColumnInfo], overrides: dict[str, ColumnType]) -> list[ColumnInfo]:
    """Return new column infos with the visitor's corrections applied."""
    result: list[ColumnInfo] = []
    for info in columns:
        wanted = overrides.get(info.name)
        if not wanted or wanted == info.type:
            result.append(info)
            continue
        s = df[info.name]
        new = ColumnInfo(name=info.name, type=wanted, confidence=1.0, examples=info.examples, missing=info.missing,
                         distinct=info.distinct, reason="Set by you.", detected_type=info.detected_type or info.type)
        if wanted == "date":
            _, share, fmt, notes = parse_dates(s)
            new.date_format, new.notes = fmt, notes
        elif wanted == "number":
            new.number_format = parse_numbers(s)[2]
        result.append(new)
    return result


_LOWER_BETTER = re.compile(r"(hour|minute|second|duration|time|wait|delay|cost|expense|spend|bounce|churn|refund|complaint|error|defect|fail|cancel|late|backlog)", re.I)


def better_direction(name: str | None) -> Literal["up", "down"]:
    """Whether a rise is good news. For hours, costs, bounce rate and the like, lower is better."""
    return "down" if name and _LOWER_BETTER.search(name) else "up"


def suggest_aggregation(name: str) -> Literal["sum", "mean"]:
    """Adding up hours, rates or scores means nothing, so those default to the average."""
    return "mean" if _MEAN_NAME.search(name) else "sum"

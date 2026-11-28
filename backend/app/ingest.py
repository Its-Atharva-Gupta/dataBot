"""Read an uploaded CSV or XLSX file into a DataFrame, in memory, enforcing the demo limits.

CSV values are read as text (blank cells become missing). Type detection decides what each column
is. XLSX keeps Excel's own types, so real Excel dates and numbers survive.
"""

from __future__ import annotations

import csv
import io
import zipfile
from dataclasses import dataclass, field
from pathlib import PurePath

import pandas as pd

from app import errors

SUPPORTED = (".csv", ".xlsx")
ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")  # latin-1 accepts any byte, so it is the last resort
DELIMITERS = ",;\t|"


@dataclass
class Table:
    df: pd.DataFrame
    file_type: str
    sheet: str | None = None
    notes: list[str] = field(default_factory=list)


def read_table(filename: str, data: bytes, *, max_bytes: int, max_rows: int) -> Table:
    ext = PurePath(filename or "").suffix.lower()
    if ext not in SUPPORTED:
        raise errors.unsupported_type(ext)
    if len(data) > max_bytes:
        raise errors.too_large(max_bytes // (1024 * 1024))
    if not data.strip():
        raise errors.empty_file()

    table = _read_xlsx(data) if ext == ".xlsx" else _read_csv(data)
    table.df = _tidy(table.df, table.notes)  # raises empty_file / no_rows
    if len(table.df) > max_rows:
        raise errors.too_many_rows(len(table.df), max_rows)
    return table


def _read_csv(data: bytes) -> Table:
    if data[:4] == b"PK\x03\x04" or b"\x00" in data[:4096]:
        raise errors.not_really(".csv")  # a zip/xlsx or other binary file renamed to .csv
    notes: list[str] = []
    text = None
    for enc in ENCODINGS:
        try:
            text = data.decode(enc)
            if enc != "utf-8-sig":
                notes.append(f"Read with {enc} text encoding.")
            break
        except UnicodeDecodeError:
            continue
    assert text is not None

    sample = text[:65536]
    try:
        delimiter = csv.Sniffer().sniff(sample, delimiters=DELIMITERS).delimiter
    except csv.Error:
        delimiter = ","
    try:
        df = pd.read_csv(io.StringIO(text), sep=delimiter, dtype=str, header=None, skipinitialspace=True)
    except pd.errors.EmptyDataError as exc:
        raise errors.empty_file() from exc
    except (pd.errors.ParserError, ValueError) as exc:
        raise errors.unreadable("some rows have a different number of columns than the header. Check the file in a spreadsheet app.") from exc
    return Table(df=df, file_type="csv", notes=notes)


def _read_xlsx(data: bytes) -> Table:
    if data[:4] != b"PK\x03\x04":
        raise errors.not_really(".xlsx")
    try:
        sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, engine="openpyxl", header=None)
    except (zipfile.BadZipFile, KeyError, ValueError) as exc:
        raise errors.unreadable("it may be damaged or password-protected. Open it in Excel and save a fresh copy.") from exc
    notes: list[str] = []
    non_empty = [(name, df) for name, df in sheets.items() if not df.dropna(how="all").empty]
    if not non_empty:
        first = next(iter(sheets.values()), pd.DataFrame())
        return Table(df=first, file_type="xlsx", sheet=next(iter(sheets), None))
    name, df = non_empty[0]
    if len(non_empty) > 1:
        notes.append(f"Used the first sheet with data, '{name}'. The file has {len(non_empty)} sheets with data.")
    return Table(df=df, file_type="xlsx", sheet=str(name), notes=notes)


def _tidy(raw: pd.DataFrame, notes: list[str]) -> pd.DataFrame:
    """Files are read with header=None so repeated headers aren't silently renamed by pandas.
    The first non-empty row is the header; the rest is the body."""
    raw = raw.dropna(how="all")
    if raw.empty:
        raise errors.empty_file()
    header, body = raw.iloc[0].tolist(), raw.iloc[1:].dropna(how="all")
    if body.empty:
        raise errors.no_rows()

    names: list[str] = []
    seen: dict[str, int] = {}
    keep: list[int] = []
    renamed = 0
    for i, col in enumerate(header):
        name = "" if pd.isna(col) else str(col).strip()
        if not name and body.iloc[:, i].isna().all():
            continue  # a blank column with no header and no values
        keep.append(i)
        if not name:
            name = f"Column {i + 1}"
            renamed += 1
        if name in seen:
            seen[name] += 1
            name = f"{name} ({seen[name]})"
            renamed += 1
        else:
            seen[name] = 1
        names.append(name)
    df = body.iloc[:, keep].copy()
    df.columns = names
    if renamed:
        notes.append(f"Renamed {renamed} blank or repeated column header{'s' if renamed > 1 else ''}.")
    # Text cells: trim spaces; cells that are only spaces become missing.
    for col in df.columns:
        if df[col].dtype == object or pd.api.types.is_string_dtype(df[col]):
            df[col] = df[col].map(lambda v: v.strip() if isinstance(v, str) else v).replace("", pd.NA)
    df = df.dropna(how="all").reset_index(drop=True)
    if df.empty:
        raise errors.no_rows()
    return _restore_types(df)


def _restore_types(df: pd.DataFrame) -> pd.DataFrame:
    """With header=None, Excel columns come back as object because the header row is text.
    Re-infer them so real Excel dates and numbers keep their types. CSV columns stay text."""
    out = df.copy()
    for col in out.columns:
        s = out[col]
        if s.dtype == object and s.map(lambda v: not isinstance(v, str)).all():
            out[col] = pd.Series(s.tolist(), index=s.index).infer_objects()
    return out

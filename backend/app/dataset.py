"""A loaded file: the raw table, the detected columns, the typed table and the profile.
Lives only in memory (see store.py)."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

import pandas as pd

from app import errors
from app.detect import ColumnInfo, ColumnType, apply_overrides, convert, detect
from app.ingest import read_table
from app.profile import build_profile


@dataclass
class Dataset:
    filename: str
    file_type: str
    sheet: str | None
    raw: pd.DataFrame
    columns: list[ColumnInfo]
    typed: pd.DataFrame
    profile: dict
    notes: list[str]
    sample: str | None = None
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    created: float = field(default_factory=time.time)
    last_used: float = field(default_factory=time.time)
    plans: dict = field(default_factory=dict)     # cached plan results, cleared when column types change

    @property
    def units(self) -> dict[str, str | None]:
        return {c.name: (c.number_format.unit if c.number_format else None) for c in self.columns}

    @property
    def types(self) -> dict[str, ColumnType]:
        return {c.name: c.type for c in self.columns}

    def touch(self) -> None:
        self.last_used = time.time()

    def retype(self, overrides: dict[str, ColumnType]) -> None:
        unknown = [k for k in overrides if k not in self.types]
        if unknown:
            raise errors.AppError("unknown_column", f"There is no column named '{unknown[0]}' in this file.", 422)
        self.columns = apply_overrides(self.raw, self.columns, overrides)
        self.typed = convert(self.raw, self.columns)
        self.profile = build_profile(self.typed, self.columns)
        self.plans.clear()


def build_dataset(filename: str, data: bytes, *, max_bytes: int, max_rows: int, sample: str | None = None) -> Dataset:
    table = read_table(filename, data, max_bytes=max_bytes, max_rows=max_rows)
    columns = detect(table.df)
    if not any(c.type == "number" for c in columns):
        raise errors.no_number_columns()
    for c in columns:
        c.detected_type = c.type
    typed = convert(table.df, columns)
    return Dataset(filename=filename, file_type=table.file_type, sheet=table.sheet, raw=table.df, columns=columns,
                   typed=typed, profile=build_profile(typed, columns), notes=table.notes, sample=sample)

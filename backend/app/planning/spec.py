"""The dashboard spec: what the planner (AI or rules) hands to the code. Only these shapes exist,
so a plan can only ever pick from the block catalogue."""

from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field

Size = Literal["full", "two-thirds", "half", "third"]
SIZE_COLS: dict[str, int] = {"full": 12, "two-thirds": 8, "half": 6, "third": 4}
KpiKind = Literal["total", "average", "latest", "change", "count", "max", "min"]


class MeasureSpec(BaseModel):
    model_config = ConfigDict(extra="ignore")
    column: str | None = None
    agg: Literal["sum", "mean", "count"] = "sum"


class _Block(BaseModel):
    model_config = ConfigDict(extra="ignore")
    size: Size = "half"
    question: str = ""
    measure: MeasureSpec | None = None  # overrides the dashboard measure for this block only
    id: str | None = None               # set by the validator; stable across filters


class KpiRow(_Block):
    type: Literal["kpi_row"] = "kpi_row"
    size: Size = "full"
    kpis: list[KpiKind] = Field(default_factory=lambda: ["total", "average", "latest", "change"])


class Trend(_Block):
    type: Literal["trend"] = "trend"
    size: Size = "full"
    date: str
    split: str | None = None


class Bar(_Block):
    type: Literal["bar"] = "bar"
    category: str
    top: int = 10


class Stacked(_Block):
    type: Literal["stacked"] = "stacked"
    x: str
    series: str


class Histogram(_Block):
    type: Literal["histogram"] = "histogram"
    column: str


class Donut(_Block):
    type: Literal["donut"] = "donut"
    category: str


class Heatmap(_Block):
    type: Literal["heatmap"] = "heatmap"
    rows: str                      # a category, or a date column for the weekday modes
    cols: str | None = None        # a category; unused in the weekday modes
    mode: Literal["categories", "weekday_hour", "weekday_week"] = "categories"


class Scatter(_Block):
    type: Literal["scatter"] = "scatter"
    x: str
    y: str
    color: str | None = None


class Performers(_Block):
    type: Literal["performers"] = "performers"
    size: Size = "full"
    category: str
    n: int = 5


class Table(_Block):
    type: Literal["table"] = "table"
    rows: str
    cols: str | None = None


Block = Annotated[Union[KpiRow, Trend, Bar, Stacked, Histogram, Donut, Heatmap, Scatter, Performers, Table],
                  Field(discriminator="type")]
BLOCK_TYPES = ["kpi_row", "trend", "bar", "stacked", "histogram", "donut", "heatmap", "scatter", "performers", "table"]


class DashboardSpec(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str = ""
    measure: MeasureSpec
    date: str | None = None
    filters: list[str] = Field(default_factory=list)
    blocks: list[Block] = Field(default_factory=list)
    planner: Literal["ai", "rules"] = "rules"
    notes: list[str] = Field(default_factory=list)  # what the validator changed, for the dev log

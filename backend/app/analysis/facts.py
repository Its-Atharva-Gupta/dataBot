"""Facts: every figure the summary is allowed to use, taken from the computed blocks.

Each fact has an id, a label in words, the value, its unit, how it was calculated, and the names it
is about (periods, categories). The summary model receives this list and nothing else, and the
number-check matches every figure in its reply against it."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal

from app.analysis.format import fmt, fmt_pct, fmt_signed

FactKind = Literal["value", "share", "change_pct", "change_abs", "stat"]
MAX_FACTS = 40


@dataclass
class Fact:
    id: str
    label: str
    value: float
    unit: str | None
    display: str
    formula: str
    kind: FactKind = "value"
    names: list[str] = field(default_factory=list)

    @property
    def is_percent(self) -> bool:
        return self.unit == "%"

    @property
    def signed(self) -> bool:
        return self.kind in ("change_pct", "change_abs")

    def to_dict(self) -> dict:
        return asdict(self)

    def for_model(self) -> dict:
        return {"id": self.id, "label": self.label, "value": self.display, "names": self.names}


class _Facts:
    def __init__(self):
        self.items: list[Fact] = []
        self._ids: set[str] = set()

    def add(self, id: str, label: str, value, unit: str | None, formula: str, kind: FactKind = "value",
            names: list[str] | None = None, display: str | None = None) -> None:
        if value is None or id in self._ids:
            return
        value = float(value)
        if display is None:
            if kind == "change_pct":
                display = fmt_pct(value, signed=True)
            elif kind == "change_abs":
                display = fmt_signed(value, unit)
            elif kind == "share":
                display = fmt_pct(value)
            elif kind == "stat":
                display = f"{value:.2f}"
            else:
                display = fmt(value, unit)
        self._ids.add(id)
        self.items.append(Fact(id, label, value, unit, display, formula, kind, [n for n in (names or []) if n]))


def build_facts(spec, data_by_id: dict[str, dict]) -> list[Fact]:
    f = _Facts()
    for block in spec.blocks:
        d = data_by_id.get(block.id) or {}
        if d.get("empty"):
            continue
        m = d.get("measure") or {}
        unit = m.get("unit")
        what = _measure_words(m)
        bid = block.type if block.type == "kpi_row" else block.id
        t = block.type

        if t == "kpi_row":
            for k in d.get("kpis", []):
                kind = k["kind"]
                if kind == "change":
                    ch = k.get("change") or {}
                    names = [ch.get("latest_label"), ch.get("previous_label")]
                    if ch.get("pct") is not None:
                        f.add("kpi.change_pct", f"Change in {what}, {ch['latest_label']} vs {ch['previous_label']}", ch["pct"], "%",
                              k["formula"], "change_pct", names)
                    if ch.get("abs") is not None:
                        f.add("kpi.change_abs", f"Difference in {what}, {ch['latest_label']} minus {ch['previous_label']}", ch["abs"], unit,
                              f"{fmt(ch.get('latest'), unit)} − {fmt(ch.get('previous'), unit)}", "change_abs", names)
                    if ch.get("previous") is not None:
                        f.add("kpi.previous", f"{what.capitalize()} in {ch['previous_label']}", ch["previous"], unit,
                              f"{m.get('describe')} in {ch['previous_label']}", "value", [ch.get("previous_label")])
                elif kind == "latest":
                    f.add("kpi.latest", f"{what.capitalize()} in {k['label']}" + (" (partial period)" if k.get("partial") else ""),
                          k["value"], k.get("unit"), k["formula"], "value", [k["label"]])
                else:
                    f.add(f"kpi.{kind}", k["label"], k["value"], k.get("unit"), k["formula"])
            for dr in d.get("drivers", []):
                col, name, last, prev = dr["column"], dr["name"], dr["latest_label"], dr["previous_label"]
                key = f"kpi.{_slug(col)}"
                f.add(f"{key}.driver_abs", f"Biggest change by {col}: {name}, {last} vs {prev}", dr["diff"], unit,
                      f"{fmt(dr['latest'], unit)} − {fmt(dr['previous'], unit)} for {name}; the largest change of any {col}",
                      "change_abs", [name, last, prev])
                if dr.get("pct") is not None:
                    f.add(f"{key}.driver_pct", f"Change for {col} {name}, {last} vs {prev}", dr["pct"], "%",
                          f"({fmt(dr['latest'], unit)} − {fmt(dr['previous'], unit)}) ÷ {fmt(dr['previous'], unit)}",
                          "change_pct", [name, last, prev])

        elif t == "trend":
            pts = [p for p in d.get("points", []) if p.get("value") is not None]
            if len(pts) >= 3:
                hi = max(pts, key=lambda p: p["value"])
                lo = min(pts, key=lambda p: p["value"])
                f.add(f"{bid}.peak", f"Highest {what} in one period: {hi['label']}", hi["value"], unit,
                      f"{m.get('describe')} per period; the highest is {hi['label']}", "value", [hi["label"]])
                f.add(f"{bid}.low", f"Lowest {what} in one period: {lo['label']}", lo["value"], unit,
                      f"{m.get('describe')} per period; the lowest is {lo['label']}", "value", [lo["label"]])
            if len(pts) >= 2 and pts[0]["value"]:
                a, b = pts[0], pts[-1]
                pct = (b["value"] - a["value"]) / abs(a["value"]) * 100
                f.add(f"{bid}.range_change", f"Change in {what} from {a['label']} to {b['label']}", pct, "%",
                      f"({fmt(b['value'], unit)} − {fmt(a['value'], unit)}) ÷ {fmt(a['value'], unit)}", "change_pct",
                      [a["label"], b["label"]])

        elif t in ("bar", "donut"):
            items = d.get("items", [])
            cat = getattr(block, "category", "")
            for rank, it in enumerate(items[:3] if t == "bar" else items, 1):
                if it["name"] == "Other" and t == "bar":
                    continue
                f.add(f"{bid}.{_slug(it['name'])}.value", f"{what.capitalize()} for {cat} {it['name']}", it["value"], unit,
                      f"{m.get('describe')} where {cat} is {it['name']}", "value", [it["name"]])
                if it.get("share") is not None:
                    f.add(f"{bid}.{_slug(it['name'])}.share", f"Share of {what} from {cat} {it['name']}", it["share"], "%",
                          f"{fmt(it['value'], unit)} ÷ {fmt(d.get('total'), unit)} total", "share", [it["name"]])
            other = d.get("other")
            if t == "bar" and other and other.get("share") is not None:
                f.add(f"{bid}.other.share", f"Share of {what} from the other {other['count']} {cat} values", other["share"], "%",
                      f"{fmt(other['value'], unit)} ÷ {fmt(d.get('total'), unit)} total", "share", ["Other"])

        elif t == "stacked" and d.get("x_kind") == "date" and len(d.get("x_full", [])) >= 2:
            last, prev = d["x_full"][-1], d["x_full"][-2]
            moves = []
            for s in d.get("series", []):
                a, b = s["values"][-2], s["values"][-1]
                if a is not None and b is not None:
                    moves.append((b - a, s["name"], a, b))
            if moves:
                diff, name, a, b = max(moves, key=lambda x: abs(x[0]))
                f.add(f"{bid}.driver_abs", f"Biggest change by {block.series}: {name}, {last} vs {prev}", diff, unit,
                      f"{fmt(b, unit)} − {fmt(a, unit)} for {name}; the largest change of any {block.series}", "change_abs",
                      [name, last, prev])
                if a:
                    f.add(f"{bid}.driver_pct", f"Change for {block.series} {name}, {last} vs {prev}", (b - a) / abs(a) * 100, "%",
                          f"({fmt(b, unit)} − {fmt(a, unit)}) ÷ {fmt(a, unit)}", "change_pct", [name, last, prev])

        elif t == "performers":
            label = (d.get("change_label") or "").removeprefix("vs ")
            rows = d.get("top", []) + d.get("bottom", [])
            if d.get("top"):
                top = d["top"][0]
                f.add(f"{bid}.top", f"Highest {what} by {block.category}: {top['name']}", top["value"], unit,
                      f"{m.get('describe')} where {block.category} is {top['name']}", "value", [top["name"]])
            if d.get("bottom"):
                low = d["bottom"][0]
                f.add(f"{bid}.bottom", f"Lowest {what} by {block.category}: {low['name']}", low["value"], unit,
                      f"{m.get('describe')} where {block.category} is {low['name']}", "value", [low["name"]])
            changes = [r for r in rows if r.get("change_pct") is not None]
            if changes and label:
                up = max(changes, key=lambda r: r["change_pct"])
                down = min(changes, key=lambda r: r["change_pct"])
                f.add(f"{bid}.riser", f"Biggest rise by {block.category}: {up['name']}, vs {label}", up["change_pct"], "%",
                      f"Change in {what} for {up['name']} in the latest period vs {label}", "change_pct", [up["name"], label])
                if down is not up:
                    f.add(f"{bid}.faller", f"Biggest fall by {block.category}: {down['name']}, vs {label}", down["change_pct"], "%",
                          f"Change in {what} for {down['name']} in the latest period vs {label}", "change_pct", [down["name"], label])

        elif t == "histogram":
            st = d.get("stats") or {}
            col = block.column
            hunit = m.get("unit") if m.get("column") == col else None
            f.add(f"{bid}.median", f"Median {col}", st.get("median"), hunit, f"Middle value of {st.get('count', 0):,} {col} values")
            f.add(f"{bid}.mean", f"Average {col}", st.get("mean"), hunit, f"Sum of {col} ÷ {st.get('count', 0):,} values")

        elif t == "heatmap" and d.get("cells"):
            x, y, v = max((c for c in d["cells"] if c[2] is not None), key=lambda c: c[2])
            xl, yl = d["x"][x], d["y"][y]
            f.add(f"{bid}.max", f"Highest {what} on the grid: {yl}, {xl}", v, unit,
                  f"{m.get('describe')} for {yl} and {xl}", "value", [yl, xl])

        elif t == "scatter" and d.get("r") is not None:
            f.add(f"{bid}.r", f"Correlation between {block.x} and {block.y} (r)", d["r"], None,
                  f"Pearson correlation over {d.get('total', 0):,} rows", "stat")

        if len(f.items) >= MAX_FACTS:
            break
    return f.items[:MAX_FACTS]


def _measure_words(m: dict) -> str:
    if m.get("agg") == "count":
        return "rows"
    name = str(m.get("column") or "value").replace("_", " ")
    return f"average {name}" if m.get("agg") == "mean" else name


def _slug(s: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "_" for ch in str(s)).strip("_")[:30] or "item"

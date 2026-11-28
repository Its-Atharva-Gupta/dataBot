"""Number formatting shared by formulas, facts and the summary checker, so a figure is always
written the same way: 1,234,567 · 45.6 · 3.25 · 12.3% · $1,200."""

from __future__ import annotations

CURRENCY = "$€£₹¥"


def fmt(x: float | None, unit: str | None = None) -> str:
    if x is None:
        return "n/a"
    a = abs(x)
    if a >= 1000 or float(x).is_integer():
        body = f"{a:,.0f}"
    elif a >= 10:
        body = f"{a:,.1f}".rstrip("0").rstrip(".")
    else:
        body = f"{a:,.2f}".rstrip("0").rstrip(".")
    sign = "−" if x < 0 and body.strip("0.,") else ""
    if unit == "%":
        return f"{sign}{body}%"
    if unit and unit in CURRENCY:
        return f"{sign}{unit}{body}"
    return f"{sign}{body}"


def fmt_pct(x: float | None, signed: bool = False) -> str:
    if x is None:
        return "n/a"
    body = f"{abs(x):.1f}%"
    if signed:
        return ("+" if x > 0 else "−" if x < 0 else "") + body
    return ("−" if x < 0 else "") + body


def fmt_signed(x: float | None, unit: str | None = None) -> str:
    if x is None:
        return "n/a"
    return ("+" if x > 0 else "") + fmt(x, unit)

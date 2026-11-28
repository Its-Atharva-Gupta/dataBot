"""The number-check: every figure in a summary bullet must match a calculated fact.

For each bullet:
1. Known names (category values like "North", "Tier 1") and period mentions ("March", "Q1 2025")
   are found first, so the digits inside them aren't mistaken for figures.
2. Every remaining number ("12%", "1.2M", "$3,400", "4.5", "−8.1%") must equal a fact rounded to the
   precision it is written with: 12.3 passes as "12%" or "12.3%", "15%" fails. Percentages only match
   percentage facts.
3. Direction words must agree with the sign: "dropped 12%" fails when the fact is +12%.
4. Periods and category names mentioned must belong to the facts the bullet uses, so "mostly in the
   West" fails when the figure is about the North.
5. A bullet must contain at least one checked figure; a claim with nothing to check isn't allowed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.analysis.facts import Fact

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_MONTH_WORD = (r"(January|February|March|April|May|June|July|August|September|October|November|December|"
               r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)\.?")
# Case-sensitive on purpose: "May" is a month, "may" is a verb.
_PERIOD = re.compile(rf"\b(?:[Ww]eek of\s+\d{{1,2}}\s+)?(?:\d{{1,2}}\s+)?{_MONTH_WORD}(?![a-z])(?:\s+\d{{1,2}}(?!\d))?(?:,?\s+((?:19|20)\d{{2}}))?\b|\bQ([1-4])(?:\s+((?:19|20)\d{{2}}))?\b")
_NUMBER = re.compile(
    r"(?<![\w.])(?P<sign>[+\-−])?\s?(?P<cur>[$€£₹¥])?\s?"
    r"(?P<int>\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3}|\d+)(?P<frac>\.\d+)?"
    r"(?:\s?(?P<suffix>%|percent\b|per cent\b|k\b|K\b|m\b|M\b|bn\b|million\b|billion\b|thousand\b))?"
)
_SCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "bn": 1e9, "billion": 1e9}
DOWN = re.compile(r"\b(fell|fall|falls|falling|drop|dropped|drops|dropping|declin\w*|decreas\w*|down|lower|slipp\w*|slid|lost|loss|shrank|shrunk|dip\w*|cut|less|reduc\w*|weak\w*)\b", re.I)
GENERIC_NAMES = {"Other", "Others", "All"}
UP = re.compile(r"\b(rose|rise|rises|rising|grew|grow|grows|growing|growth|increas\w*|up|higher|gain\w*|jump\w*|climb\w*|more|surg\w*|boost\w*|improv\w*|strong\w*)\b", re.I)


@dataclass
class Span:
    start: int
    end: int
    fact_id: str


@dataclass
class BulletCheck:
    text: str
    ok: bool
    problems: list[str] = field(default_factory=list)
    spans: list[Span] = field(default_factory=list)
    used: list[str] = field(default_factory=list)


def _periods_of(names: list[str]) -> tuple[set[int], set[int], set[int]]:
    months, years, quarters = set(), set(), set()
    for n in names:
        for m in re.finditer(rf"(?<![A-Za-z]){_MONTH_WORD}(?![a-z])", n):
            months.add(MONTHS[m.group(1).lower()[:3]])
        years.update(int(y) for y in re.findall(r"\b((?:19|20)\d{2})\b", n))
        quarters.update(int(q) for q in re.findall(r"\bQ([1-4])\b", n))
    return months, years, quarters


def check_bullet(text: str, cited: list[str], facts: list[Fact], known_names: set[str]) -> BulletCheck:
    by_id = {f.id: f for f in facts}
    cited_facts = [by_id[i] for i in cited if i in by_id]
    problems: list[str] = []
    spans: list[Span] = []
    used: list[Fact] = list(cited_facts)
    masked = list(text)

    def mask(a: int, b: int) -> None:
        for i in range(a, b):
            masked[i] = "\x00"

    # 1a. known names, longest first
    mentioned: list[str] = []
    for name in sorted(known_names, key=len, reverse=True):
        if not name or len(name) < 2 or name in GENERIC_NAMES:
            continue
        for m in re.finditer(rf"(?<![\w]){re.escape(name)}(?![\w])", text):
            if "\x00" in "".join(masked[m.start():m.end()]):
                continue
            mentioned.append(name)
            mask(m.start(), m.end())
    # 1b. period mentions
    period_mentions: list[tuple[str, int | None, int | None, int | None]] = []
    for m in _PERIOD.finditer("".join(masked)):
        month = MONTHS[m.group(1).lower()[:3]] if m.group(1) else None
        year = int(m.group(2) or m.group(4)) if (m.group(2) or m.group(4)) else None
        quarter = int(m.group(3)) if m.group(3) else None
        period_mentions.append((m.group(0), month, year, quarter))
        mask(m.start(), m.end())

    # 2-3. numbers
    flat = "".join(masked)
    for m in _NUMBER.finditer(flat):
        raw = m.group(0).strip()
        start = m.start() + (len(m.group(0)) - len(m.group(0).lstrip()))
        int_part, frac = m.group("int"), m.group("frac") or ""
        suffix = (m.group("suffix") or "").lower()
        if re.fullmatch(r"(19|20)\d{2}", int_part) and not frac and not suffix and not m.group("cur"):
            year = int(int_part)
            if not any(year in _periods_of(f.names + [f.label])[1] for f in facts):
                problems.append(f"Mentions the year {year}, which no calculated figure covers.")
            continue
        value = float(int_part.replace(",", "") + frac)
        is_pct = suffix in ("%", "percent", "per cent")
        scale = _SCALE.get(suffix, 1.0)
        decimals = len(frac) - 1 if frac else 0
        if decimals == 0 and not frac:
            trailing = len(int_part.replace(",", "")) - len(int_part.replace(",", "").rstrip("0"))
            step = 10 ** min(trailing, max(len(int_part.replace(",", "")) - 2, 0)) if value else 1
        else:
            step = 10 ** (-decimals)
        tol = 0.5 * step * scale + 1e-9
        written = value * scale
        pool = cited_facts + [f for f in facts if f not in cited_facts]
        match = next((f for f in pool if f.is_percent == is_pct and abs(abs(f.value) - written) <= tol), None)
        if match is None:
            problems.append(f"“{raw}” doesn't match any calculated figure.")
            continue
        if match not in used:
            used.append(match)
        spans.append(Span(start, m.end(), match.id))
        if match.signed:
            sign = m.group("sign")
            if sign in ("-", "−") and match.value > 0:
                problems.append(f"“{raw}” is written as a fall, but {match.label.lower()} is a rise.")
                continue
            if sign == "+" and match.value < 0:
                problems.append(f"“{raw}” is written as a rise, but {match.label.lower()} is a fall.")
                continue
            word = _direction_near(flat, m.start(), m.end())
            if word == "down" and match.value > 0:
                problems.append(f"Says {raw} went down, but {match.label.lower()} went up.")
            elif word == "up" and match.value < 0:
                problems.append(f"Says {raw} went up, but {match.label.lower()} went down.")

    # 4. names and periods must belong to the facts used
    used_names = [n for f in used for n in f.names] + [f.label for f in used]
    months, years, quarters = _periods_of(used_names)
    for name in dict.fromkeys(mentioned):
        if not any(name == n or name in n for n in used_names):
            problems.append(f"Mentions {name}, but none of its figures are about {name}.")
    for phrase, month, year, quarter in period_mentions:
        if month and month not in months:
            problems.append(f"Mentions {phrase}, which isn't the period of its figures.")
        elif quarter and quarter not in quarters:
            problems.append(f"Mentions {phrase}, which isn't the period of its figures.")
        elif year and year not in years:
            problems.append(f"Mentions {phrase}, which isn't the period of its figures.")

    # 5. something to check
    if not spans and not problems:
        problems.append("Has no figures to check.")
    return BulletCheck(text=text, ok=not problems, problems=problems, spans=spans, used=[f.id for f in used])


def _direction_near(text: str, start: int, end: int) -> str | None:
    """The direction word closest before the number (within its clause), else right after it."""
    before = re.split(r"[.;,]| while | but | whereas | and ", text[max(0, start - 60):start])[-1]
    hits = [(m.start(), "down") for m in DOWN.finditer(before)] + [(m.start(), "up") for m in UP.finditer(before)]
    if hits:
        return max(hits)[1]
    after = re.split(r"[.;,]| while | but | whereas | and ", text[end:end + 25])[0]
    d, u = DOWN.search(after), UP.search(after)
    if d and (not u or d.start() < u.start()):
        return "down"
    if u:
        return "up"
    return None

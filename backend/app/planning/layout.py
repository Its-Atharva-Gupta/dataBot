"""Pack blocks onto a 12-column grid in their given order. Rows are always filled exactly: when the
next block doesn't fit, the last block in the row widens. Widths stay in {4, 6, 8, 12}."""

from __future__ import annotations

from app.planning.spec import SIZE_COLS

COLS_SIZE = {v: k for k, v in SIZE_COLS.items()}
GRID = 12


def pack(blocks: list) -> list[list[int]]:
    """Set each block's final size in place. Returns the rows as lists of widths (for tests)."""
    rows: list[list] = []
    current: list = []
    used = 0
    for b in blocks:
        w = SIZE_COLS[b.size]
        if used + w > GRID:
            _close(current, used)
            rows.append(current)
            current, used = [], 0
        current.append(b)
        used += w
    if current:
        _close(current, used)
        rows.append(current)
    return [[SIZE_COLS[b.size] for b in row] for row in rows]


def _close(row: list, used: int) -> None:
    gap = GRID - used
    if gap and row:
        last = row[-1]
        last.size = COLS_SIZE[SIZE_COLS[last.size] + gap]

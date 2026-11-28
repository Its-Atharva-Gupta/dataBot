"""Daily AI budget: a global cap across all visitors plus per-visitor daily caps per action.
In memory, reset at midnight UTC. One Uvicorn worker, so one counter."""

from __future__ import annotations

import threading
from collections import defaultdict
from datetime import datetime, timezone

PER_VISITOR_DAILY = {"plan": 30, "ask": 30, "summary": 20}


class Budget:
    def __init__(self, daily_cap: int, per_visitor: dict[str, int] | None = None, clock=None):
        self.daily_cap = daily_cap
        self.per_visitor = per_visitor or PER_VISITOR_DAILY
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._lock = threading.Lock()
        self._day = self._today()
        self._total = 0
        self._visitors: dict[tuple[str, str], int] = defaultdict(int)

    def _today(self):
        return self._clock().date()

    def _roll(self):
        today = self._today()
        if today != self._day:
            self._day, self._total = today, 0
            self._visitors.clear()

    def try_spend(self, visitor: str, action: str) -> str | None:
        """Reserve one AI call. Returns None when allowed, or the reason it isn't."""
        with self._lock:
            self._roll()
            if self._total >= self.daily_cap:
                return "daily_cap"
            limit = self.per_visitor.get(action)
            if limit is not None and self._visitors[(visitor, action)] >= limit:
                return "visitor_cap"
            self._total += 1
            self._visitors[(visitor, action)] += 1
            return None

    @property
    def used_today(self) -> int:
        with self._lock:
            self._roll()
            return self._total

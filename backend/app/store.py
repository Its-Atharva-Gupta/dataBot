"""In-memory dataset store. Nothing is written to disk or a database.

A dataset expires `ttl` seconds after it was last used; a sweeper removes expired ones every few
minutes, and reads of an expired dataset fail even between sweeps. A cap on the number of datasets
keeps memory bounded: past it, the least recently used one is removed first."""

from __future__ import annotations

import asyncio
import threading
import time

from app import errors
from app.dataset import Dataset

SWEEP_SECONDS = 300
MAX_DATASETS = 100


class Store:
    def __init__(self, ttl_seconds: float, max_datasets: int = MAX_DATASETS, clock=time.time):
        self.ttl = ttl_seconds
        self.max = max_datasets
        self._clock = clock
        self._items: dict[str, Dataset] = {}
        self._lock = threading.Lock()

    def put(self, ds: Dataset) -> Dataset:
        with self._lock:
            ds.last_used = self._clock()
            self._items[ds.id] = ds
            while len(self._items) > self.max:
                oldest = min(self._items.values(), key=lambda d: d.last_used)
                del self._items[oldest.id]
        return ds

    def get(self, dataset_id: str) -> Dataset:
        with self._lock:
            ds = self._items.get(dataset_id)
            if ds is None or self._expired(ds):
                self._items.pop(dataset_id, None)
                raise errors.not_found()
            ds.last_used = self._clock()
            return ds

    def delete(self, dataset_id: str) -> bool:
        with self._lock:
            return self._items.pop(dataset_id, None) is not None

    def sweep(self) -> int:
        with self._lock:
            dead = [k for k, d in self._items.items() if self._expired(d)]
            for k in dead:
                del self._items[k]
            return len(dead)

    def expires_in(self, ds: Dataset) -> float:
        return max(0.0, ds.last_used + self.ttl - self._clock())

    def __len__(self) -> int:
        return len(self._items)

    def _expired(self, ds: Dataset) -> bool:
        return self._clock() - ds.last_used > self.ttl


async def sweeper(store: Store, every: float = SWEEP_SECONDS) -> None:
    while True:
        await asyncio.sleep(every)
        store.sweep()

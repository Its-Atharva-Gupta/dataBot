"""The three synthetic sample datasets and their saved plans."""

from __future__ import annotations

import json
from pathlib import Path

from app.dataset import Dataset, build_dataset

DIR = Path(__file__).resolve().parents[1] / "samples"

SAMPLES: dict[str, dict] = {
    "retail_sales": {
        "file": "retail_sales.xlsx",
        "title": "Retail sales",
        "description": "Monthly sales by region, channel and product category, 2024 to 2025",
    },
    "website_traffic": {
        "file": "website_traffic.csv",
        "title": "Website traffic",
        "description": "Daily sessions, conversions and bounce rate by traffic source, June to November 2025",
    },
    "support_tickets": {
        "file": "support_tickets.csv",
        "title": "Support tickets",
        "description": "Tickets by category, priority and status, with resolution time and satisfaction",
    },
}


def listing() -> list[dict]:
    out = []
    for key, meta in SAMPLES.items():
        path = DIR / meta["file"]
        out.append({"key": key, "title": meta["title"], "description": meta["description"],
                    "file_type": path.suffix.lstrip("."), "synthetic": True})
    return out


def load_sample(key: str) -> Dataset:
    meta = SAMPLES[key]
    path = DIR / meta["file"]
    return build_dataset(meta["file"], path.read_bytes(), max_bytes=10 << 20, max_rows=50_000, sample=key)


def saved_plan(key: str) -> dict | None:
    """The plan made once by the AI planner (scripts/plan_samples.py), if it exists."""
    path = DIR / "plans" / f"{key}.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text())

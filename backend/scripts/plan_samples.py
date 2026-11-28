"""Ask the configured AI planner to plan each sample once, and save the validated plans to
samples/plans/. The app then loads those instead of calling the AI, so the samples open instantly
and look the same every time. Review the printed plans before committing them.

Needs PLANNER_PROVIDER and its API key in .env.

Usage:  uv run python scripts/plan_samples.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai.budget import Budget  # noqa: E402
from app.ai.providers import planner_model  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.samples import SAMPLES, load_sample  # noqa: E402
from app.planning import ai_planner  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "samples" / "plans"


def main() -> int:
    settings = get_settings()
    model = planner_model(settings)
    if model is None:
        print("No AI planner configured. Set PLANNER_PROVIDER and DEEPSEEK_API_KEY in .env.")
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    for key in SAMPLES:
        ds = load_sample(key)
        result = ai_planner.plan(ds.profile, model, Budget(10), "plan-samples", timeout=60)
        if result.planned_by == "rules":
            print(f"{key}: the AI planner failed ({result.fallback_reason}); nothing saved.")
            continue
        payload = {"planned_by": result.planned_by, "spec": result.spec.model_dump()}
        (OUT / f"{key}.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
        print(f"\n{key}: planned by {result.planned_by}")
        for b in result.spec.blocks:
            print(f"  {b.type:11s} {b.size:10s} {b.question}")
        for n in result.spec.notes:
            print(f"  note: {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

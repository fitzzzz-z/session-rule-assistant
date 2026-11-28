"""Eval catalog loader. Does not score a real engine yet."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "eval" / "case-types" / "catalog.json"


def load_eval_summary() -> dict[str, Any]:
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    groups = []
    for item in catalog["case_types"]:
        groups.append(
            {
                "type": item["id"],
                "title": item["title"],
                "role": item["role"],
                "placeholder_cases": item["placeholder_cases"],
                "baseline_locked": item["role"] != "smoke",
                "results": [],
            }
        )
    return {
        "baseline_policy": catalog["baseline_policy"],
        "engine_status": "not_implemented",
        "groups": groups,
    }

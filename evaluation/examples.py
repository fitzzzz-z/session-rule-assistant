"""Load synthetic example fixtures. This module must not import tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "data" / "synthetic" / "examples"


def load_example(name: str) -> dict[str, Any]:
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def load_case(name: str) -> tuple[str | None, dict[str, Any] | None, list[dict[str, Any]] | None]:
    raw = load_example(name)
    if "case" in raw or "candidates" in raw or "question" in raw:
        if "segments" not in raw and "status" not in raw:
            return raw.get("question"), raw.get("case"), raw.get("candidates")
    return None, raw, None

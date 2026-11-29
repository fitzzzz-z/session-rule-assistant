from __future__ import annotations

import os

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


LLM_ENV_KEYS = (
    "SESSION_RULE_LLM_ROUTING",
    "SESSION_RULE_LLM_API_KEY",
    "SESSION_RULE_LLM_BASE_URL",
    "SESSION_RULE_LLM_MODEL",
    "SESSION_RULE_LLM_TIMEOUT",
    "SESSION_RULE_LLM_ALLOW_NETWORK",
)


def isolate_llm_env() -> None:
    """Drop LLM env vars so default tests never make outbound calls."""
    for key in LLM_ENV_KEYS:
        os.environ.pop(key, None)

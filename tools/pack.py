"""Load the local clause pack. Never invent clause ids or versions."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PACK_PATH = ROOT / "rules" / "clauses.v1-draft.json"

_PACK: dict[str, Any] | None = None


def load_pack() -> dict[str, Any]:
    global _PACK
    if _PACK is None:
        _PACK = json.loads(PACK_PATH.read_text(encoding="utf-8"))
    return _PACK


def pack_timezone() -> str:
    return str(load_pack().get("timezone") or "Asia/Shanghai")


def clause_by_id() -> dict[str, dict[str, Any]]:
    return {clause["id"]: clause for clause in load_pack().get("clauses", [])}


def citations_for(*clause_ids: str) -> list[dict[str, str]]:
    """Return contract-shaped citations for ids that exist in the pack."""
    found: list[dict[str, str]] = []
    index = clause_by_id()
    for clause_id in clause_ids:
        clause = index.get(clause_id)
        if clause is None:
            continue
        found.append({"clause_id": clause["id"], "version": str(clause["version"])})
    return found

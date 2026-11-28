"""Trace / justification-chain shapes, independent of orchestrator implementation."""

from __future__ import annotations

import uuid
from typing import Any


def new_trace_id() -> str:
    return uuid.uuid4().hex[:12]


def empty_trace(reason: str) -> dict[str, Any]:
    return {
        "trace_id": new_trace_id(),
        "clauses_used": [],
        "tools_called": [],
        "decision_reason": reason,
        "missing_fields": [],
        "conflicts": [],
        "ambiguities": [],
    }

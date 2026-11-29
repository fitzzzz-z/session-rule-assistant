"""Trace / justification-chain shapes, independent of orchestrator implementation."""

from __future__ import annotations

import uuid
from typing import Any


def new_trace_id() -> str:
    return uuid.uuid4().hex[:12]


def make_trace(
    *,
    decision_reason: str,
    clauses_used: list[dict[str, str]] | None = None,
    tools_called: list[dict[str, str]] | None = None,
    missing_fields: list[str] | None = None,
    conflicts: list[str] | None = None,
    ambiguities: list[str] | None = None,
    anomaly: str | None = None,
    routing: dict[str, Any] | None = None,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Build a contract-shaped justification chain. anomaly and routing are optional but always present."""
    return {
        "trace_id": trace_id or new_trace_id(),
        "clauses_used": list(clauses_used or []),
        "tools_called": list(tools_called or []),
        "decision_reason": decision_reason,
        "missing_fields": list(missing_fields or []),
        "conflicts": list(conflicts or []),
        "ambiguities": list(ambiguities or []),
        "anomaly": anomaly,
        "routing": routing,
    }


def empty_trace(reason: str) -> dict[str, Any]:
    return make_trace(decision_reason=reason)

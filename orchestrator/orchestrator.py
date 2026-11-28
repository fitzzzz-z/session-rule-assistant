"""Replaceable orchestrator. This skeleton does not perform real adjudication."""

from __future__ import annotations

from typing import Any

from tools.calculate import CalculateTool
from tools.refuse import RefuseTool
from tools.retrieve import RetrieveTool
from trace.models import empty_trace


class Orchestrator:
    def __init__(self) -> None:
        self.retrieve = RetrieveTool()
        self.calculate = CalculateTool()
        self.refuse = RefuseTool()

    def adjudicate(self, payload: dict[str, Any]) -> dict[str, Any]:
        # Intentionally no routing or rule reasoning in the skeleton.
        trace = empty_trace(
            "编排器尚未实现。接口已打通；正式实现须先分流拒答 / 不适用，再检索条款，需要数字时才计算。"
        )
        return {
            "verdict": {
                "kind": "not_implemented",
                "hours": None,
                "planned_hours": (payload.get("case") or {}).get("planned_hours"),
                "duration_hours": None,
                "summary": "这是骨架占位，尚未给出真实裁决。",
            },
            "citations": [],
            "trace": trace,
        }

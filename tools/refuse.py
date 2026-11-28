"""Refusal / non-applicability / ambiguity placeholder."""

from __future__ import annotations

from typing import Any

from tools.base import ToolResult


class RefuseTool:
    name = "refuse"

    def insufficient_evidence(self, missing_fields: list[str], conflicts: list[str] | None = None) -> ToolResult:
        return ToolResult(
            tool=self.name,
            ok=True,
            reason="证据不足：应说明缺什么，不得默认扣或不扣。",
            data={"kind": "insufficient_evidence", "missing_fields": missing_fields, "conflicts": conflicts or []},
        )

    def ambiguous(self, ambiguities: list[str]) -> ToolResult:
        return ToolResult(
            tool=self.name,
            ok=True,
            reason="课次不唯一：应列出歧义，不得猜测一条。",
            data={"kind": "ambiguous", "ambiguities": ambiguities},
        )

    def not_applicable(self, reason: str) -> ToolResult:
        return ToolResult(
            tool=self.name,
            ok=True,
            reason=reason or "循环课不适用一对一课时或课消，不得编造折算。",
            data={"kind": "not_applicable"},
        )

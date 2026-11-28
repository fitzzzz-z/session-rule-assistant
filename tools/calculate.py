"""Duration-hour calculation placeholder. Per-segment, then sum."""

from __future__ import annotations

from typing import Any

from tools.base import ToolResult


class CalculateTool:
    name = "calculate"

    def calculate_duration_hours(self, segments: list[dict[str, Any]] | None) -> ToolResult:
        return ToolResult(
            tool=self.name,
            ok=False,
            reason="计算未实现。实现时须按分段独立套档再加总，不得先合并再算。",
            data={"duration_hours": None, "per_segment": []},
        )

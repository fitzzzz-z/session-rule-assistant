"""Tool result shapes. Implementations are placeholders."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolResult:
    tool: str
    ok: bool
    reason: str
    data: dict[str, Any] = field(default_factory=dict)

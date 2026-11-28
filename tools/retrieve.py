"""Retrieve applicable clauses from the local pack. Do not invent clauses."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tools.base import ToolResult

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "rules" / "clauses.v1-draft.json"


class RetrieveTool:
    name = "retrieve"

    def retrieve(self, question: str, case: dict[str, Any] | None = None) -> ToolResult:
        pack = json.loads(PACK.read_text(encoding="utf-8"))
        return ToolResult(
            tool=self.name,
            ok=False,
            reason="检索未实现。真实实现只能返回条款包中的编号，不得生成新条款。",
            data={"pack_id": pack.get("pack_id"), "clause_ids": []},
        )

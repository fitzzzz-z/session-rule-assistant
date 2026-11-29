"""Shared request handling for CLI and Web. No rule reasoning here."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from orchestrator.llm import CompleteChat
from orchestrator.orchestrator import Orchestrator

ROOT = Path(__file__).resolve().parents[1]


def load_contract() -> dict[str, Any]:
    return json.loads((ROOT / "api" / "contract.json").read_text(encoding="utf-8"))


def adjudicate(
    payload: dict[str, Any],
    *,
    complete_chat: CompleteChat | None = None,
) -> dict[str, Any]:
    question = (payload or {}).get("question")
    if not isinstance(question, str) or not question.strip():
        return {
            "verdict": {
                "kind": "insufficient_evidence",
                "hours": None,
                "planned_hours": None,
                "duration_hours": None,
                "summary": "请求缺少问题文本。",
            },
            "citations": [],
            "trace": {
                "trace_id": "req-invalid",
                "clauses_used": [],
                "tools_called": [],
                "decision_reason": "接口合同校验失败：question 必填。",
                "missing_fields": ["question"],
                "conflicts": [],
                "ambiguities": [],
                "anomaly": None,
                "routing": None,
            },
        }
    return Orchestrator(complete_chat=complete_chat).adjudicate(payload)

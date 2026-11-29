"""Deterministic orchestrator: refuse first, then retrieve, then calculate if needed."""

from __future__ import annotations

from typing import Any

from orchestrator.llm import CompleteChat
from orchestrator.routing import resolve_intent
from tools.calculate import CalculateTool
from tools.pack import clause_by_id
from tools.refuse import RefuseTool
from tools.retrieve import RetrieveTool
from trace.models import make_trace


def merge_citations(*groups: list[dict[str, str]] | None) -> list[dict[str, str]]:
    """Keep first-seen pack citations; drop any id not in the current pack."""
    known = clause_by_id()
    merged: list[dict[str, str]] = []
    seen: set[str] = set()
    for group in groups:
        for citation in group or []:
            clause_id = citation.get("clause_id")
            if not clause_id or clause_id not in known or clause_id in seen:
                continue
            version = str(known[clause_id]["version"])
            merged.append({"clause_id": clause_id, "version": version})
            seen.add(clause_id)
    return merged


def _planned_hours(case: dict[str, Any] | None) -> Any:
    if not case:
        return None
    return case.get("planned_hours")


def _summary_for_computed(kind: str, hours: Any, duration_hours: Any, priority_source: Any) -> str:
    if kind == "no_deduct":
        return "不扣课，有效课消为 0。"
    hours_text = "0" if hours == 0 else str(hours)
    if priority_source == "manual":
        return f"应当扣课，有效课消为 {hours_text}（已使用手动扣课，0 为合法调整）。" if hours == 0 else f"应当扣课，有效课消为 {hours_text}（采用手动扣课值）。"
    if duration_hours is not None and hours is not None and float(duration_hours) != float(hours):
        return f"应当扣课，有效课消为 {hours_text}（跟计划课时，与按时长算出的 {duration_hours} 课时不一致）。"
    return f"应当扣课，有效课消为 {hours_text}。"


class Orchestrator:
    def __init__(self, complete_chat: CompleteChat | None = None) -> None:
        self.retrieve = RetrieveTool()
        self.calculate = CalculateTool()
        self.refuse = RefuseTool()
        self.complete_chat = complete_chat

    def adjudicate(self, payload: dict[str, Any]) -> dict[str, Any]:
        payload = payload or {}
        question = payload.get("question")
        case = payload.get("case")
        candidates = payload.get("candidates")
        tools_called: list[dict[str, str]] = []

        routing = resolve_intent(question, payload, complete_chat=self.complete_chat)
        routing_data = routing.to_dict()
        hours_intent = routing.asks_one_on_one_hours

        refused = self.refuse.inspect(
            question=question,
            case=case,
            candidates=candidates,
            asks_one_on_one_hours=hours_intent,
        )
        tools_called.append({"tool": refused.tool, "reason": refused.reason})

        retrieved = self.retrieve.retrieve(
            question=question,
            case=case,
            candidates=candidates,
            asks_one_on_one_hours=hours_intent,
        )
        tools_called.append({"tool": retrieved.tool, "reason": retrieved.reason})

        if refused.data.get("applies"):
            citations = merge_citations(refused.citations, retrieved.citations)
            reason = refused.reason
            return {
                "verdict": {
                    "kind": refused.data.get("kind") or "insufficient_evidence",
                    "hours": None,
                    "planned_hours": _planned_hours(case),
                    "duration_hours": None,
                    "summary": reason,
                },
                "citations": citations,
                "trace": make_trace(
                    decision_reason=reason,
                    clauses_used=citations,
                    tools_called=tools_called,
                    missing_fields=refused.data.get("missing_fields") or [],
                    conflicts=refused.data.get("conflicts") or [],
                    ambiguities=refused.data.get("ambiguities") or [],
                    anomaly=refused.data.get("anomaly"),
                    routing=routing_data,
                ),
            }

        calculated = self.calculate.evaluate(case)
        tools_called.append({"tool": calculated.tool, "reason": calculated.reason})

        if not calculated.ok:
            # Safety net: refuse should have caught these. Never use partial hours.
            citations = merge_citations(calculated.citations, retrieved.citations, refused.citations)
            reason = calculated.reason or "证据不足：不得使用不完整的计算结果。"
            return {
                "verdict": {
                    "kind": "insufficient_evidence",
                    "hours": None,
                    "planned_hours": calculated.data.get("planned_hours", _planned_hours(case)),
                    "duration_hours": None,
                    "summary": reason,
                },
                "citations": citations,
                "trace": make_trace(
                    decision_reason=reason,
                    clauses_used=citations,
                    tools_called=tools_called,
                    missing_fields=calculated.data.get("missing_fields") or [],
                    conflicts=calculated.data.get("conflicts") or [],
                    ambiguities=[],
                    anomaly=calculated.data.get("anomaly"),
                    routing=routing_data,
                ),
            }

        should_deduct = calculated.data.get("should_deduct")
        if should_deduct is True:
            kind = "deduct"
        elif should_deduct is False:
            kind = "no_deduct"
        else:
            kind = "insufficient_evidence"
        hours = calculated.data.get("hours") if kind in {"deduct", "no_deduct"} else None
        duration_hours = calculated.data.get("duration_hours")
        planned = calculated.data.get("planned_hours", _planned_hours(case))
        citations = merge_citations(calculated.citations, retrieved.citations)
        reason = calculated.reason
        summary = _summary_for_computed(kind, hours, duration_hours, calculated.data.get("priority_source"))
        return {
            "verdict": {
                "kind": kind,
                "hours": hours,
                "planned_hours": planned,
                "duration_hours": duration_hours,
                "summary": summary,
            },
            "citations": citations,
            "trace": make_trace(
                decision_reason=reason,
                clauses_used=citations,
                tools_called=tools_called,
                missing_fields=[],
                conflicts=[],
                ambiguities=[],
                anomaly=calculated.data.get("anomaly"),
                routing=routing_data,
            ),
        }

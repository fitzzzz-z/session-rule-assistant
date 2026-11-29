"""Deterministic refusal: insufficient evidence, anomaly, not applicable, or ambiguity."""

from __future__ import annotations

from typing import Any

from tools.base import ToolResult
from tools.calculate import (
    DEDUCT_STATUSES,
    NO_DEDUCT_STATUSES,
    duration_from_segments,
    resolve_priority_hours,
    status_deduction,
)
from tools.pack import citations_for

# Question text that asks about one-on-one hours or consumption.
ONE_ON_ONE_HOURS_MARKERS = (
    "课时",
    "课消",
    "扣课",
    "扣多少",
    "扣不扣",
    "一对一",
    "折算",
    "折成",
)

# More specific no-deduct phrases first, so「不要扣课」is not read as「扣课」.
NO_DEDUCT_NOTE_MARKERS = (
    "不要扣课",
    "请不要扣",
    "不用扣",
    "不扣课",
    "不扣",
    "已请假",
    "请假",
    "已取消",
    "取消",
    "补课",
    "待上",
)
DEDUCT_NOTE_MARKERS = (
    "已到课",
    "缺勤",
    "迟到",
    "要扣课",
    "需要扣",
    "请扣课",
)


def is_one_on_one_hours_question(question: str | None) -> bool:
    if not question or not str(question).strip():
        return False
    text = str(question)
    return any(marker in text for marker in ONE_ON_ONE_HOURS_MARKERS)


def notes_conflict_with_status(status: Any, notes: Any) -> str | None:
    if not status or not isinstance(notes, str) or not notes.strip():
        return None
    text = notes
    has_no_deduct = any(marker in text for marker in NO_DEDUCT_NOTE_MARKERS)
    has_deduct = any(marker in text for marker in DEDUCT_NOTE_MARKERS)
    if status in DEDUCT_STATUSES and has_no_deduct:
        return f"状态为「{status}」（应扣课），但备注表示不扣或请假/取消/补课。"
    if status in NO_DEDUCT_STATUSES and has_deduct:
        return f"状态为「{status}」（不扣课），但备注表示已到课或应扣。"
    return None


def _format_candidate(candidate: dict[str, Any]) -> str:
    session_id = candidate.get("session_id") or "未编号"
    subject = candidate.get("subject_ref") or "主体未标"
    date = candidate.get("date") or "日期未标"
    parts = []
    for segment in candidate.get("segments") or []:
        start = segment.get("start") or "?"
        end = segment.get("end") or "?"
        parts.append(f"{start}–{end}")
    when = "、".join(parts) if parts else "时段未标"
    return f"{session_id}（{subject}，{date}，{when}）"


def identity_ambiguities(
    case: dict[str, Any] | None,
    candidates: list[dict[str, Any]] | None,
) -> list[str]:
    if not candidates or len(candidates) <= 1:
        return []
    remaining = list(candidates)
    case = case or {}
    session_id = case.get("session_id")
    if session_id:
        remaining = [item for item in remaining if item.get("session_id") == session_id]
        if len(remaining) <= 1:
            return []
        return [_format_candidate(item) for item in remaining]
    if case.get("subject_ref"):
        remaining = [item for item in remaining if item.get("subject_ref") == case.get("subject_ref")]
    if case.get("date"):
        remaining = [item for item in remaining if item.get("date") == case.get("date")]
    case_segments = case.get("segments") or []
    case_times = [
        (segment.get("start"), segment.get("end"))
        for segment in case_segments
        if segment.get("start") or segment.get("end")
    ]
    if case_times:
        narrowed = []
        for item in remaining:
            item_times = [
                (segment.get("start"), segment.get("end"))
                for segment in (item.get("segments") or [])
            ]
            if any(time in item_times for time in case_times):
                narrowed.append(item)
        remaining = narrowed
    if len(remaining) > 1:
        return [_format_candidate(item) for item in remaining]
    return []


class RefuseTool:
    name = "refuse"

    def insufficient_evidence(
        self,
        missing_fields: list[str],
        conflicts: list[str] | None = None,
        reason: str | None = None,
        citations: list[dict[str, str]] | None = None,
        anomaly: str | None = None,
    ) -> ToolResult:
        return ToolResult(
            tool=self.name,
            ok=True,
            reason=reason or "证据不足：应说明缺什么，不得默认扣或不扣。",
            data={
                "kind": "insufficient_evidence",
                "applies": True,
                "missing_fields": missing_fields,
                "conflicts": conflicts or [],
                "ambiguities": [],
                "anomaly": anomaly,
            },
            citations=citations or citations_for("R-EVID-001"),
        )

    def ambiguous(
        self,
        ambiguities: list[str],
        reason: str | None = None,
        citations: list[dict[str, str]] | None = None,
    ) -> ToolResult:
        return ToolResult(
            tool=self.name,
            ok=True,
            reason=reason or "课次不唯一：应列出歧义，不得猜测一条。",
            data={
                "kind": "ambiguous",
                "applies": True,
                "missing_fields": [],
                "conflicts": [],
                "ambiguities": ambiguities,
                "anomaly": None,
            },
            citations=citations or citations_for("R-ID-001"),
        )

    def not_applicable(self, reason: str, citations: list[dict[str, str]] | None = None) -> ToolResult:
        return ToolResult(
            tool=self.name,
            ok=True,
            reason=reason or "循环课不适用一对一课时或课消，不得编造折算。",
            data={
                "kind": "not_applicable",
                "applies": True,
                "missing_fields": [],
                "conflicts": [],
                "ambiguities": [],
                "anomaly": None,
            },
            citations=citations or citations_for("R-SCOPE-001"),
        )

    def inspect(
        self,
        question: str | None = None,
        case: dict[str, Any] | None = None,
        candidates: list[dict[str, Any]] | None = None,
        asks_one_on_one_hours: bool | None = None,
    ) -> ToolResult:
        """Apply refusal hard rules in the documented triage order. Do not fill or guess fields."""
        ambiguities = identity_ambiguities(case, candidates)
        if ambiguities:
            return self.ambiguous(
                ambiguities,
                reason="仅凭主体、日期、时段无法唯一确定一条课次，列出候选后停止，不猜测。",
            )

        case = case or {}
        hours_intent = (
            is_one_on_one_hours_question(question)
            if asks_one_on_one_hours is None
            else bool(asks_one_on_one_hours)
        )
        if case.get("is_recurring_group") is True and hours_intent:
            label = case.get("recurring_class_label")
            label_text = f"「{label}」" if label else "循环课"
            return self.not_applicable(
                reason=f"{label_text}不适用一对一课时折算与课消规则，不得编造折算。",
            )

        missing: list[str] = []
        conflicts: list[str] = []
        citations: list[dict[str, str]] = []
        reasons: list[str] = []
        anomaly: str | None = None

        duration = duration_from_segments(
            case.get("segments"),
            date=case.get("date"),
            timezone=case.get("timezone"),
        )
        if not duration["ok"]:
            for field in duration["missing_fields"]:
                if field not in missing:
                    missing.append(field)
            conflicts.extend(duration["conflicts"])
            reasons.append(duration["reason"])
            for citation in duration["citations"]:
                if citation not in citations:
                    citations.append(citation)

        priority = resolve_priority_hours(case)
        if not priority["ok"]:
            for field in priority["missing_fields"]:
                if field not in missing:
                    missing.append(field)
            conflicts.extend(priority["conflicts"])
            reasons.append(priority["reason"])
            if priority.get("anomaly"):
                anomaly = priority["anomaly"]
            for citation in priority["citations"]:
                if citation not in citations:
                    citations.append(citation)

        policy = status_deduction(case.get("status"))
        if not policy["ok"]:
            for field in policy["missing_fields"]:
                if field not in missing:
                    missing.append(field)
            conflicts.extend(policy["conflicts"])
            reasons.append(policy["reason"])
            for citation in policy["citations"]:
                if citation not in citations:
                    citations.append(citation)

        note_conflict = notes_conflict_with_status(case.get("status"), case.get("notes"))
        if note_conflict:
            conflicts.append(note_conflict)
            reasons.append("备注与状态相互矛盾，应停止并说明矛盾，不得默认扣或不扣。")
            for citation in citations_for("R-STATUS-003"):
                if citation not in citations:
                    citations.append(citation)

        if missing or conflicts:
            return self.insufficient_evidence(
                missing_fields=missing,
                conflicts=conflicts,
                reason=" ".join(reasons) if reasons else "证据不足：应说明缺什么，不得默认扣或不扣。",
                citations=citations or citations_for("R-EVID-001"),
                anomaly=anomaly,
            )

        return ToolResult(
            tool=self.name,
            ok=True,
            reason="未触发拒答条件。",
            data={
                "kind": None,
                "applies": False,
                "missing_fields": [],
                "conflicts": [],
                "ambiguities": [],
                "anomaly": None,
            },
            citations=[],
        )

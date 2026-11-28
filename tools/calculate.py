"""Deterministic duration, effective-consumption, and status deduction rules."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from tools.base import ToolResult
from tools.pack import citations_for, pack_timezone

CLOCK_RE = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$")

DEDUCT_STATUSES = frozenset({"已到课", "迟到", "缺勤"})
NO_DEDUCT_STATUSES = frozenset({"待上", "请假", "已取消", "补课"})
KNOWN_STATUSES = DEDUCT_STATUSES | NO_DEDUCT_STATUSES


def hours_for_minutes(minutes: float) -> float:
    """Apply R-DUR-001. minutes must be > 0."""
    if minutes <= 0:
        raise ValueError("有效时长必须大于 0，不得默认套档。")
    if minutes < 45:
        return 0.5
    if minutes < 90:
        return 1.0
    return 2.0


def _timezone(name: str | None) -> ZoneInfo:
    return ZoneInfo(name or pack_timezone())


def parse_timepoint(
    value: Any,
    date: str | None,
    timezone: str | None,
) -> tuple[datetime | None, bool, str | None]:
    """Parse HH:MM or ISO datetime.

    Returns (datetime, is_clock_time, error). error is a short machine label.
    """
    if value is None:
        return None, False, "missing"
    if not isinstance(value, str) or not value.strip():
        return None, False, "missing"
    text = value.strip()
    tz = _timezone(timezone)
    match = CLOCK_RE.match(text)
    if match:
        hour, minute = int(match.group(1)), int(match.group(2))
        second = int(match.group(3) or 0)
        if hour > 23 or minute > 59 or second > 59:
            return None, True, "unparseable"
        if date:
            try:
                year, month, day = (int(part) for part in date.split("-"))
            except ValueError:
                return None, True, "unparseable"
        else:
            year, month, day = 2000, 1, 1
        try:
            return datetime(year, month, day, hour, minute, second, tzinfo=tz), True, None
        except ValueError:
            return None, True, "unparseable"
    try:
        normalized = text.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None, False, "unparseable"
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=tz)
    return parsed, False, None


def measure_segment(
    segment: dict[str, Any] | None,
    *,
    index: int,
    date: str | None,
    timezone: str | None,
) -> dict[str, Any]:
    start_raw = None if segment is None else segment.get("start")
    end_raw = None if segment is None else segment.get("end")
    result: dict[str, Any] = {
        "index": index,
        "start": start_raw,
        "end": end_raw,
        "minutes": None,
        "hours": None,
        "error": None,
        "missing_fields": [],
    }
    start, start_is_clock, start_err = parse_timepoint(start_raw, date, timezone)
    end, end_is_clock, end_err = parse_timepoint(end_raw, date, timezone)
    if start_err == "missing":
        result["error"] = "missing_start"
        result["missing_fields"].append(f"segments[{index}].start")
        return result
    if end_err == "missing":
        result["error"] = "missing_end"
        result["missing_fields"].append(f"segments[{index}].end")
        return result
    if start_err == "unparseable":
        result["error"] = "unparseable_start"
        result["missing_fields"].append(f"segments[{index}].start")
        return result
    if end_err == "unparseable":
        result["error"] = "unparseable_end"
        result["missing_fields"].append(f"segments[{index}].end")
        return result
    assert start is not None and end is not None
    # Clock times that cross midnight: end is the next day. Equal times are zero duration, not 24h.
    if start_is_clock and end_is_clock and end < start:
        end = end + timedelta(days=1)
    seconds = (end - start).total_seconds()
    if seconds <= 0:
        result["error"] = "non_positive_duration"
        result["minutes"] = seconds / 60.0
        return result
    minutes = seconds / 60.0
    result["minutes"] = minutes
    result["hours"] = hours_for_minutes(minutes)
    return result


def duration_from_segments(
    segments: list[dict[str, Any]] | None,
    *,
    date: str | None = None,
    timezone: str | None = None,
) -> dict[str, Any]:
    """Per-segment banding, then sum. Never merge first."""
    tz = timezone or pack_timezone()
    if not segments:
        return {
            "ok": False,
            "duration_hours": None,
            "per_segment": [],
            "missing_fields": ["segments"],
            "conflicts": [],
            "reason": "缺少时间分段，无法计算有效时长。",
            "citations": citations_for("R-DUR-003", "R-EVID-001"),
        }
    per_segment = [
        measure_segment(segment, index=index, date=date, timezone=tz)
        for index, segment in enumerate(segments)
    ]
    missing: list[str] = []
    conflicts: list[str] = []
    for item in per_segment:
        missing.extend(item["missing_fields"])
        if item["error"] == "non_positive_duration":
            conflicts.append(
                f"segments[{item['index']}] 有效时长为 0 或无法得到正时长，不得默认套档。"
            )
        elif item["error"] in {"unparseable_start", "unparseable_end"}:
            conflicts.append(f"segments[{item['index']}] 时间无法解析。")
    if any(item["error"] for item in per_segment):
        return {
            "ok": False,
            "duration_hours": None,
            "per_segment": per_segment,
            "missing_fields": missing,
            "conflicts": conflicts,
            "reason": "时间不完整或有效时长不是正数，不得默认套档。",
            "citations": citations_for("R-DUR-003", "R-EVID-001"),
        }
    hours = sum(item["hours"] for item in per_segment)
    clause_ids = ["R-DUR-001"]
    if len(per_segment) >= 2:
        clause_ids.append("R-DUR-002")
    return {
        "ok": True,
        "duration_hours": hours,
        "per_segment": per_segment,
        "missing_fields": [],
        "conflicts": [],
        "reason": (
            "相邻分段先各自按档计算再加总。"
            if len(per_segment) >= 2
            else "按有效时长三档折算。"
        ),
        "citations": citations_for(*clause_ids),
    }


def resolve_priority_hours(case: dict[str, Any] | None) -> dict[str, Any]:
    """有效课消跟计划课时，除非勾选手动扣课。0 是合法手动值。不回退、不挑看起来更圆的数。"""
    case = case or {}
    planned = case.get("planned_hours")
    use_manual = case.get("use_manual_deduction")
    manual = case.get("manual_deduction_hours")
    if use_manual is True:
        if manual is None:
            return {
                "ok": False,
                "priority_hours": None,
                "priority_source": None,
                "planned_hours": planned,
                "anomaly": "manual_deduction_missing_value",
                "missing_fields": ["manual_deduction_hours"],
                "conflicts": [],
                "reason": "已勾选使用手动扣课，但手动扣课时数缺失，不得回退到计划课时或时长课时。",
                "citations": citations_for("R-CONS-002", "R-EVID-001"),
            }
        if not isinstance(manual, (int, float)) or isinstance(manual, bool) or manual < 0:
            return {
                "ok": False,
                "priority_hours": None,
                "priority_source": None,
                "planned_hours": planned,
                "anomaly": "manual_deduction_invalid_value",
                "missing_fields": ["manual_deduction_hours"],
                "conflicts": [f"手动扣课时数无效：{manual!r}。"],
                "reason": "已勾选使用手动扣课，但手动扣课时数不是非负数，不得回退。",
                "citations": citations_for("R-CONS-002", "R-EVID-001"),
            }
        return {
            "ok": True,
            "priority_hours": float(manual),
            "priority_source": "manual",
            "planned_hours": planned,
            "anomaly": None,
            "missing_fields": [],
            "conflicts": [],
            "reason": "已勾选使用手动扣课，有效课消采用手动值（0 为合法调整）。",
            "citations": citations_for("R-CONS-002"),
        }
    if planned is None:
        return {
            "ok": False,
            "priority_hours": None,
            "priority_source": None,
            "planned_hours": None,
            "anomaly": None,
            "missing_fields": ["planned_hours"],
            "conflicts": [],
            "reason": "未使用手动扣课且计划课时缺失，不得用时长课时顶替。",
            "citations": citations_for("R-CONS-003", "R-EVID-001"),
        }
    if not isinstance(planned, (int, float)) or isinstance(planned, bool) or planned < 0:
        return {
            "ok": False,
            "priority_hours": None,
            "priority_source": None,
            "planned_hours": planned,
            "anomaly": None,
            "missing_fields": ["planned_hours"],
            "conflicts": [f"计划课时无效：{planned!r}。"],
            "reason": "计划课时不是非负数，不得改用时长课时。",
            "citations": citations_for("R-CONS-003", "R-EVID-001"),
        }
    return {
        "ok": True,
        "priority_hours": float(planned),
        "priority_source": "planned",
        "planned_hours": planned,
        "anomaly": None,
        "missing_fields": [],
        "conflicts": [],
        "reason": "未使用手动扣课，有效课消等于计划课时，即使它与时长课时不一致。",
        "citations": citations_for("R-CONS-001"),
    }


def status_deduction(status: Any) -> dict[str, Any]:
    if status is None or (isinstance(status, str) and not status.strip()):
        return {
            "ok": False,
            "should_deduct": None,
            "status": status,
            "missing_fields": ["status"],
            "conflicts": [],
            "reason": "状态缺失，不得默认扣课或默认不扣。",
            "citations": citations_for("R-STATUS-003", "R-EVID-001"),
        }
    if status in DEDUCT_STATUSES:
        return {
            "ok": True,
            "should_deduct": True,
            "status": status,
            "missing_fields": [],
            "conflicts": [],
            "reason": f"状态为「{status}」，应当扣课。",
            "citations": citations_for("R-STATUS-001"),
        }
    if status in NO_DEDUCT_STATUSES:
        return {
            "ok": True,
            "should_deduct": False,
            "status": status,
            "missing_fields": [],
            "conflicts": [],
            "reason": f"状态为「{status}」，不扣课，有效课消为 0。",
            "citations": citations_for("R-STATUS-002"),
        }
    return {
        "ok": False,
        "should_deduct": None,
        "status": status,
        "missing_fields": ["status"],
        "conflicts": [f"状态「{status}」不在已知枚举中。"],
        "reason": "状态不在已知枚举中，不得默认扣课或默认不扣。",
        "citations": citations_for("R-STATUS-003", "R-EVID-001"),
    }


class CalculateTool:
    name = "calculate"

    def calculate_duration_hours(
        self,
        segments: list[dict[str, Any]] | None,
        *,
        date: str | None = None,
        timezone: str | None = None,
    ) -> ToolResult:
        computed = duration_from_segments(segments, date=date, timezone=timezone)
        return ToolResult(
            tool=self.name,
            ok=computed["ok"],
            reason=computed["reason"],
            data={
                "duration_hours": computed["duration_hours"],
                "per_segment": computed["per_segment"],
                "missing_fields": computed["missing_fields"],
                "conflicts": computed["conflicts"],
            },
            citations=computed["citations"],
        )

    def resolve_priority_hours(self, case: dict[str, Any] | None) -> ToolResult:
        computed = resolve_priority_hours(case)
        return ToolResult(
            tool=self.name,
            ok=computed["ok"],
            reason=computed["reason"],
            data={
                "priority_hours": computed["priority_hours"],
                "priority_source": computed["priority_source"],
                "planned_hours": computed["planned_hours"],
                "anomaly": computed["anomaly"],
                "missing_fields": computed["missing_fields"],
                "conflicts": computed["conflicts"],
            },
            citations=computed["citations"],
        )

    def status_deduction(self, status: Any) -> ToolResult:
        computed = status_deduction(status)
        return ToolResult(
            tool=self.name,
            ok=computed["ok"],
            reason=computed["reason"],
            data={
                "should_deduct": computed["should_deduct"],
                "status": computed["status"],
                "missing_fields": computed["missing_fields"],
                "conflicts": computed["conflicts"],
            },
            citations=computed["citations"],
        )

    def evaluate(self, case: dict[str, Any] | None) -> ToolResult:
        """Compute duration, priority hours, and final 有效课消 without guessing."""
        case = case or {}
        duration = duration_from_segments(
            case.get("segments"),
            date=case.get("date"),
            timezone=case.get("timezone"),
        )
        priority = resolve_priority_hours(case)
        policy = status_deduction(case.get("status"))

        missing = list(duration["missing_fields"])
        for field in priority["missing_fields"] + policy["missing_fields"]:
            if field not in missing:
                missing.append(field)
        conflicts = list(duration["conflicts"])
        for item in priority["conflicts"] + policy["conflicts"]:
            if item not in conflicts:
                conflicts.append(item)

        citations = []
        for block in (duration, priority, policy):
            for citation in block["citations"]:
                if citation not in citations:
                    citations.append(citation)

        should_deduct = policy["should_deduct"] if policy["ok"] else None
        hours = None
        if policy["ok"] and should_deduct is False:
            hours = 0.0
        elif policy["ok"] and should_deduct is True and priority["ok"]:
            hours = priority["priority_hours"]

        ok = duration["ok"] and priority["ok"] and policy["ok"]
        reasons = [duration["reason"], priority["reason"], policy["reason"]]
        if not ok:
            failed = []
            if not duration["ok"]:
                failed.append(duration["reason"])
            if not priority["ok"]:
                failed.append(priority["reason"])
            if not policy["ok"]:
                failed.append(policy["reason"])
            reason = " ".join(failed)
        else:
            reason = " ".join(reasons)

        return ToolResult(
            tool=self.name,
            ok=ok,
            reason=reason,
            data={
                "duration_hours": duration["duration_hours"],
                "per_segment": duration["per_segment"],
                "planned_hours": case.get("planned_hours"),
                "priority_hours": priority["priority_hours"],
                "priority_source": priority["priority_source"],
                "anomaly": priority.get("anomaly"),
                "status": case.get("status"),
                "should_deduct": should_deduct,
                "hours": hours,
                "missing_fields": missing,
                "conflicts": conflicts,
            },
            citations=citations,
        )

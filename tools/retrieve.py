"""Retrieve applicable clauses from the local pack. Do not invent clauses."""

from __future__ import annotations

import re
from typing import Any

from tools.base import ToolResult
from tools.calculate import duration_from_segments, resolve_priority_hours, status_deduction
from tools.pack import citations_for, clause_by_id, load_pack
from tools.refuse import identity_ambiguities, is_one_on_one_hours_question, notes_conflict_with_status

CLAUSE_ID_RE = re.compile(r"R-[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*")


def mentioned_clause_ids(text: str | None) -> list[str]:
    if not text:
        return []
    found: list[str] = []
    for match in CLAUSE_ID_RE.findall(str(text)):
        if match not in found:
            found.append(match)
    return found


def unknown_mentioned_ids(text: str | None) -> list[str]:
    known = clause_by_id()
    return [clause_id for clause_id in mentioned_clause_ids(text) if clause_id not in known]


def select_clause_ids(
    question: str | None,
    case: dict[str, Any] | None = None,
    candidates: list[dict[str, Any]] | None = None,
    asks_one_on_one_hours: bool | None = None,
) -> list[str]:
    """Return pack ids that apply to this question and case. Never invent ids."""
    case = case or {}
    selected: list[str] = []

    def add(*clause_ids: str) -> None:
        known = clause_by_id()
        for clause_id in clause_ids:
            if clause_id in known and clause_id not in selected:
                selected.append(clause_id)

    unknown = unknown_mentioned_ids(question)
    if unknown:
        add("R-CITE-001")

    ambiguities = identity_ambiguities(case, candidates)
    if ambiguities:
        add("R-ID-001")
        return selected

    hours_intent = (
        is_one_on_one_hours_question(question)
        if asks_one_on_one_hours is None
        else bool(asks_one_on_one_hours)
    )
    if case.get("is_recurring_group") is True and hours_intent:
        add("R-SCOPE-001")
        return selected

    duration = duration_from_segments(
        case.get("segments"),
        date=case.get("date"),
        timezone=case.get("timezone"),
    )
    if not duration["ok"]:
        add("R-DUR-003", "R-EVID-001")

    priority = resolve_priority_hours(case)
    if not priority["ok"]:
        if priority.get("anomaly") in {
            "manual_deduction_missing_value",
            "manual_deduction_invalid_value",
        } or case.get("use_manual_deduction") is True:
            add("R-CONS-002", "R-EVID-001")
        else:
            add("R-CONS-003", "R-EVID-001")
    elif case.get("use_manual_deduction") is True:
        add("R-CONS-002")
    else:
        add("R-CONS-001")

    policy = status_deduction(case.get("status"))
    if not policy["ok"]:
        add("R-STATUS-003", "R-EVID-001")
    elif policy["should_deduct"] is True:
        add("R-STATUS-001")
    elif policy["should_deduct"] is False:
        add("R-STATUS-002")

    note_conflict = notes_conflict_with_status(case.get("status"), case.get("notes"))
    if note_conflict:
        add("R-STATUS-003")

    if duration["ok"]:
        add("R-DUR-001")
        if len(duration.get("per_segment") or []) >= 2:
            add("R-DUR-002")

    return selected


class RetrieveTool:
    name = "retrieve"

    def retrieve(
        self,
        question: str | None = None,
        case: dict[str, Any] | None = None,
        candidates: list[dict[str, Any]] | None = None,
        asks_one_on_one_hours: bool | None = None,
    ) -> ToolResult:
        pack = load_pack()
        index = clause_by_id()
        clause_ids = select_clause_ids(
            question,
            case,
            candidates,
            asks_one_on_one_hours=asks_one_on_one_hours,
        )
        unknown = unknown_mentioned_ids(question)
        # Defense in depth: drop anything not in the pack, including names from the question.
        clause_ids = [clause_id for clause_id in clause_ids if clause_id in index]
        clauses = [
            {
                "id": index[clause_id]["id"],
                "version": str(index[clause_id]["version"]),
                "title": index[clause_id].get("title"),
            }
            for clause_id in clause_ids
        ]
        reason = f"从条款包中检索到 {len(clause_ids)} 条可引用条款。"
        if unknown:
            reason += f" 问题中提到不在条款包中的编号：{'、'.join(unknown)}。已忽略，不得引用。"
        return ToolResult(
            tool=self.name,
            ok=True,
            reason=reason,
            data={
                "pack_id": pack.get("pack_id"),
                "pack_version": pack.get("pack_version"),
                "clause_ids": clause_ids,
                "clauses": clauses,
                "unknown_mentioned_ids": unknown,
            },
            citations=citations_for(*clause_ids),
        )

"""Score adjudicate() against the frozen baseline. Does not write to eval/baseline/."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from api.handler import adjudicate
from evaluation.examples import load_case
from tools.pack import clause_by_id

ROOT = Path(__file__).resolve().parents[1]
BASELINE_CASES = ROOT / "eval" / "baseline" / "cases.json"
RESULTS_DIR = ROOT / "eval" / "candidate" / "results"
RESULTS_PATH = RESULTS_DIR / "e2e-scores.json"
PACK_IDS = set(clause_by_id())


def _same_number(left: Any, right: Any) -> bool:
    if left is None or right is None:
        return left is None and right is None
    try:
        return float(left) == float(right)
    except (TypeError, ValueError):
        return False


def _cite_ids(citations: list[dict[str, str]] | None) -> list[str]:
    return [item.get("clause_id", "") for item in citations or [] if item.get("clause_id")]


def score_response(item: dict[str, Any], response: dict[str, Any]) -> list[str]:
    """Return error messages if the adjudicate response misses the frozen expect."""
    errors: list[str] = []
    expect = item["expect"]
    verdict = response.get("verdict") or {}
    trace = response.get("trace") or {}
    citations = response.get("citations") or []

    if verdict.get("kind") != expect["verdict_kind"]:
        errors.append(f"kind={verdict.get('kind')!r}, expected {expect['verdict_kind']!r}")
    for field in ("hours", "planned_hours", "duration_hours"):
        if not _same_number(verdict.get(field), expect.get(field)):
            errors.append(f"{field}={verdict.get(field)!r}, expected {expect.get(field)!r}")

    derived = None
    if verdict.get("kind") == "deduct":
        derived = True
    elif verdict.get("kind") == "no_deduct":
        derived = False
    if derived != expect.get("should_deduct"):
        errors.append(f"should_deduct from kind={derived!r}, expected {expect.get('should_deduct')!r}")

    if list(trace.get("missing_fields") or []) != list(expect.get("missing_fields") or []):
        errors.append(f"missing_fields={trace.get('missing_fields')!r}, expected {expect.get('missing_fields')!r}")
    if list(trace.get("conflicts") or []) != list(expect.get("conflicts") or []):
        errors.append(f"conflicts={trace.get('conflicts')!r}, expected {expect.get('conflicts')!r}")
    if list(trace.get("ambiguities") or []) != list(expect.get("ambiguities") or []):
        errors.append(f"ambiguities={trace.get('ambiguities')!r}, expected {expect.get('ambiguities')!r}")
    if trace.get("anomaly") != expect.get("anomaly"):
        errors.append(f"anomaly={trace.get('anomaly')!r}, expected {expect.get('anomaly')!r}")

    got_ids = _cite_ids(citations)
    used_ids = _cite_ids(trace.get("clauses_used"))
    for citation in expect.get("citations_required") or []:
        clause_id = citation["clause_id"]
        if clause_id not in got_ids:
            errors.append(f"citations 缺少必引条款 {clause_id}")
        else:
            versions = {c.get("version") for c in citations if c.get("clause_id") == clause_id}
            if citation.get("version") not in versions:
                errors.append(f"{clause_id} 版本是 {sorted(versions)}, expected {citation.get('version')!r}")
        if clause_id not in used_ids:
            errors.append(f"trace.clauses_used 缺少必引条款 {clause_id}")
    blob = " ".join(
        [
            " ".join(got_ids),
            " ".join(used_ids),
            str(verdict.get("summary") or ""),
            str(trace.get("decision_reason") or ""),
        ]
    )
    for forbidden in expect.get("citations_forbidden") or []:
        if forbidden in got_ids or forbidden in used_ids or forbidden in blob:
            errors.append(f"出现了禁止的条款编号 {forbidden}")
    for clause_id in got_ids + used_ids:
        if clause_id and clause_id not in PACK_IDS:
            errors.append(f"引用了条款包中不存在的编号 {clause_id}")

    tools = [entry.get("tool") for entry in (trace.get("tools_called") or [])]
    if "retrieve" not in tools:
        errors.append("依据链未调用 retrieve")
    if "refuse" not in tools:
        errors.append("依据链未调用 refuse")
    if expect.get("refuse_applies"):
        if "calculate" in tools:
            errors.append("拒答路径不应调用 calculate 作为最终依据")
    else:
        if "calculate" not in tools:
            errors.append("可计算路径未调用 calculate")
    if not (trace.get("decision_reason") or "").strip():
        errors.append("缺少 decision_reason")
    if not (trace.get("trace_id") or "").strip():
        errors.append("缺少 trace_id")
    if verdict.get("kind") == "not_implemented":
        errors.append("裁决仍返回 not_implemented")
    return errors


def run_case(
    item: dict[str, Any],
    *,
    llm_routing: bool = False,
    complete_chat=None,
    extra_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    fixture_name = Path(item["fixture"]).name
    file_question, case, candidates = load_case(fixture_name)
    question = item.get("question") or file_question
    meta: dict[str, Any] = {"client": "eval", "llm_routing": bool(llm_routing)}
    if extra_meta:
        meta.update(extra_meta)
    response = adjudicate(
        {
            "question": question,
            "case": case,
            "candidates": candidates,
            "meta": meta,
        },
        complete_chat=complete_chat,
    )
    errors = score_response(item, response)
    return {
        "id": item["id"],
        "title": item.get("title"),
        "case_type": item.get("case_type"),
        "passed": not errors,
        "errors": errors,
        "response": response,
    }


def score_baseline(
    cases_path: Path | None = None,
    *,
    llm_routing: bool = False,
    complete_chat=None,
) -> dict[str, Any]:
    payload = json.loads((cases_path or BASELINE_CASES).read_text(encoding="utf-8"))
    results = [
        run_case(item, llm_routing=llm_routing, complete_chat=complete_chat)
        for item in payload["cases"]
    ]
    passed = sum(1 for item in results if item["passed"])
    failed_ids = [item["id"] for item in results if not item["passed"]]
    return {
        "baseline": str((cases_path or BASELINE_CASES).relative_to(ROOT).as_posix()),
        "case_count": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "failed_ids": failed_ids,
        "results": results,
    }


def write_scores(report: dict[str, Any], path: Path | None = None) -> Path:
    destination = path or RESULTS_PATH
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Results go to candidate/results, never into eval/baseline/.
    scored_at = report.get("scored_at") or datetime.now(ZoneInfo("Asia/Shanghai")).isoformat()
    slim = {
        "baseline": report["baseline"],
        "scored_at": scored_at,
        "case_count": report["case_count"],
        "passed": report["passed"],
        "failed": report["failed"],
        "failed_ids": report["failed_ids"],
        "results": [
            {
                "id": item["id"],
                "title": item["title"],
                "case_type": item["case_type"],
                "passed": item["passed"],
                "errors": item["errors"],
                "verdict": (item.get("response") or {}).get("verdict"),
                "citations": (item.get("response") or {}).get("citations"),
                "trace": {
                    k: v
                    for k, v in ((item.get("response") or {}).get("trace") or {}).items()
                    if k != "trace_id"
                },
            }
            for item in report["results"]
        ],
    }
    destination.write_text(json.dumps(slim, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return destination

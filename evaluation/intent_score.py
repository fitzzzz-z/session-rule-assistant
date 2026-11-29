"""Score the non-frozen intent-paraphrase candidate set. Never writes to eval/baseline/."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from api.handler import adjudicate
from evaluation.score import run_case, write_scores
from orchestrator.routing import routing_status
from tools.refuse import is_one_on_one_hours_question

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE_CASES = ROOT / "eval" / "candidate" / "intent-paraphrases.json"
RESULTS_PATH = ROOT / "eval" / "candidate" / "results" / "intent-scores.json"

# Deterministic stand-in for tests and --mode mock-llm. Slightly broader than
# the frozen keyword list; production never uses this as the default path.
MOCK_PARAPHRASE_MARKERS = (
    "要不要扣",
    "怎么计费",
    "如何计费",
    "该不该扣",
    "要扣吗",
    "费用怎么算",
    "怎么收费",
    "如何收费",
    "该不该扣掉",
)


def mock_complete_chat(messages: list[dict[str, str]], config: dict[str, Any]) -> str:
    """Return intent JSON only. Ignore any temptation to emit hours or a verdict."""
    del config
    question = ""
    if messages:
        question = str(messages[-1].get("content") or "")
    hit = is_one_on_one_hours_question(question) or any(
        marker in question for marker in MOCK_PARAPHRASE_MARKERS
    )
    return json.dumps({"asks_one_on_one_hours": hit})


def load_intent_document(path: Path | None = None) -> dict[str, Any]:
    return json.loads((path or CANDIDATE_CASES).read_text(encoding="utf-8"))


def _routing_mode(mode: str, complete_chat) -> tuple[bool, Any]:
    if mode in {"keyword", "off"}:
        return False, None
    if mode in {"mock", "mock-llm"}:
        return True, complete_chat or mock_complete_chat
    if mode in {"llm", "on"}:
        return True, complete_chat
    raise ValueError(f"未知路由模式：{mode}")


def score_intent_cases(
    cases_path: Path | None = None,
    *,
    mode: str = "keyword",
    complete_chat=None,
) -> dict[str, Any]:
    document = load_intent_document(cases_path)
    llm_routing, chat = _routing_mode(mode, complete_chat)
    results = []
    for item in document.get("cases") or []:
        scored = run_case(item, llm_routing=llm_routing, complete_chat=chat)
        question = item.get("question") or ""
        response = scored.get("response") or {}
        trace = response.get("trace") or {}
        routing = trace.get("routing") or {}
        keyword_hit = is_one_on_one_hours_question(question)
        scored["question"] = question
        scored["keyword_hit"] = keyword_hit
        scored["keyword_expected_hit"] = bool(item.get("keyword_expected_hit"))
        scored["routing"] = routing
        results.append(scored)

    passed = sum(1 for item in results if item["passed"])
    failed_ids = [item["id"] for item in results if not item["passed"]]
    path = cases_path or CANDIDATE_CASES
    try:
        relative = path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        relative = path.as_posix()
    return {
        "candidate": relative,
        "mode": "mock-llm" if mode in {"mock", "mock-llm"} else ("llm" if llm_routing else "keyword"),
        "llm_routing": llm_routing,
        "routing_status": routing_status({"meta": {"llm_routing": llm_routing}}),
        "case_count": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "failed_ids": failed_ids,
        "results": results,
        "baseline": relative,
    }


def write_intent_scores(report: dict[str, Any], path: Path | None = None) -> Path:
    destination = path or RESULTS_PATH
    baseline_root = (ROOT / "eval" / "baseline").resolve()
    if destination.resolve() == baseline_root or baseline_root in destination.resolve().parents:
        raise ValueError("候选跑分结果不得写入 eval/baseline/")
    scored_at = report.get("scored_at") or datetime.now(ZoneInfo("Asia/Shanghai")).isoformat()
    # Reuse the slim writer, then add candidate-specific fields.
    write_scores(report, path=destination)
    slim = json.loads(destination.read_text(encoding="utf-8"))
    slim["candidate"] = report.get("candidate") or slim.get("baseline")
    slim["mode"] = report.get("mode")
    slim["llm_routing"] = report.get("llm_routing")
    slim["routing_status"] = report.get("routing_status")
    slim["scored_at"] = scored_at
    by_id = {item["id"]: item for item in report.get("results") or []}
    for row in slim.get("results") or []:
        source = by_id.get(row["id"]) or {}
        row["question"] = source.get("question")
        row["keyword_hit"] = source.get("keyword_hit")
        row["keyword_expected_hit"] = source.get("keyword_expected_hit")
        row["routing"] = source.get("routing") or (row.get("trace") or {}).get("routing")
    destination.write_text(json.dumps(slim, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return destination


def load_intent_summary(
    *,
    cases_path: Path | None = None,
    scores_path: Path | None = None,
) -> dict[str, Any]:
    document = load_intent_document(cases_path)
    path = scores_path or RESULTS_PATH
    saved = None
    parse_error = None
    if path.is_file():
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            parse_error = f"无法解析 {path.relative_to(ROOT).as_posix()}"
    scores_by_id = {item["id"]: item for item in (saved or {}).get("results") or [] if item.get("id")}
    rows = []
    for item in document.get("cases") or []:
        score = scores_by_id.get(item["id"])
        rows.append(
            {
                "id": item["id"],
                "title": item.get("title"),
                "question": item.get("question"),
                "notes": item.get("notes"),
                "fixture": item.get("fixture"),
                "case_type": item.get("case_type"),
                "keyword_expected_hit": bool(item.get("keyword_expected_hit")),
                "expect": item.get("expect"),
                "actual": None
                if score is None
                else {
                    "kind": (score.get("verdict") or {}).get("kind"),
                    "hours": (score.get("verdict") or {}).get("hours"),
                    "duration_hours": (score.get("verdict") or {}).get("duration_hours"),
                    "routing": score.get("routing") or (score.get("trace") or {}).get("routing"),
                },
                "passed": None if score is None else bool(score.get("passed")),
                "errors": list((score or {}).get("errors") or []),
                "keyword_hit": None if score is None else score.get("keyword_hit"),
                "adjudicate_href": f"/?case={item['id']}",
            }
        )
    try:
        results_path = path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        results_path = path.as_posix()
    summary = {
        "set_id": document.get("id"),
        "title": document.get("title"),
        "description": document.get("description"),
        "engine_status": "scored" if saved is not None else "not_scored",
        "results_path": results_path,
        "scored_at": None if not saved else saved.get("scored_at"),
        "mode": None if not saved else saved.get("mode"),
        "llm_routing": None if not saved else saved.get("llm_routing"),
        "routing_status": routing_status(),
        "case_count": len(rows),
        "passed": None if saved is None else sum(1 for row in rows if row["passed"] is True),
        "failed": None if saved is None else sum(1 for row in rows if row["passed"] is False),
        "failed_ids": [row["id"] for row in rows if row["passed"] is False],
        "results": rows,
    }
    if parse_error:
        summary["scores_error"] = parse_error
    return summary


def rescore_intent_and_save(
    *,
    mode: str = "keyword",
    complete_chat=None,
    scores_path: Path | None = None,
) -> dict[str, Any]:
    report = score_intent_cases(mode=mode, complete_chat=complete_chat)
    destination = write_intent_scores(report, path=scores_path)
    return load_intent_summary(scores_path=destination)

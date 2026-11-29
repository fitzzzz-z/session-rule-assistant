"""Eval catalog + frozen-baseline scores for the review page.

Reads eval/candidate/results/e2e-scores.json when present. Never writes to
eval/baseline/. A rescore must go through rescore_and_save(), which only
writes the candidate results file.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from evaluation.score import RESULTS_PATH, score_baseline, write_scores
from orchestrator.routing import routing_status

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "eval" / "case-types" / "catalog.json"
BASELINE_CASES = ROOT / "eval" / "baseline" / "cases.json"
SHANGHAI = ZoneInfo("Asia/Shanghai")


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_baseline_document(cases_path: Path | None = None) -> dict[str, Any]:
    return _read_json(cases_path or BASELINE_CASES)


def load_saved_scores(scores_path: Path | None = None) -> dict[str, Any] | None:
    path = scores_path or RESULTS_PATH
    if not path.is_file():
        return None
    try:
        payload = _read_json(path)
    except json.JSONDecodeError:
        return {"_parse_error": f"无法解析跑分文件 {path.relative_to(ROOT).as_posix()}"}
    if not isinstance(payload, dict):
        return {"_parse_error": f"跑分文件形状无效：{path.relative_to(ROOT).as_posix()}"}
    if "scored_at" not in payload:
        payload["scored_at"] = datetime.fromtimestamp(path.stat().st_mtime, SHANGHAI).isoformat()
    payload["_path"] = path
    return payload


def _expect_view(expect: dict[str, Any] | None) -> dict[str, Any] | None:
    if not expect:
        return None
    return {
        "verdict_kind": expect.get("verdict_kind"),
        "should_deduct": expect.get("should_deduct"),
        "hours": expect.get("hours"),
        "planned_hours": expect.get("planned_hours"),
        "duration_hours": expect.get("duration_hours"),
        "anomaly": expect.get("anomaly"),
        "refuse_applies": expect.get("refuse_applies"),
        "missing_fields": list(expect.get("missing_fields") or []),
        "conflicts": list(expect.get("conflicts") or []),
        "ambiguities": list(expect.get("ambiguities") or []),
        "citations_required": list(expect.get("citations_required") or []),
        "summary": expect.get("summary"),
    }


def _actual_view(score: dict[str, Any] | None) -> dict[str, Any] | None:
    if not score:
        return None
    verdict = score.get("verdict") or {}
    trace = score.get("trace") or {}
    return {
        "verdict": verdict,
        "citations": score.get("citations") or [],
        "trace": trace,
        "kind": verdict.get("kind"),
        "hours": verdict.get("hours"),
        "planned_hours": verdict.get("planned_hours"),
        "duration_hours": verdict.get("duration_hours"),
        "anomaly": trace.get("anomaly"),
        "tools_called": [entry.get("tool") for entry in (trace.get("tools_called") or [])],
    }


def _row(
    *,
    case_id: str,
    placeholder: dict[str, Any],
    baseline_case: dict[str, Any] | None,
    score: dict[str, Any] | None,
) -> dict[str, Any]:
    title = (baseline_case or {}).get("title") or placeholder.get("id")
    return {
        "id": case_id,
        "title": title,
        "question": (baseline_case or {}).get("question") or "",
        "case_highlights": (baseline_case or {}).get("case_highlights") or {},
        "fixture": (baseline_case or {}).get("fixture") or placeholder.get("fixture"),
        "case_type": (baseline_case or {}).get("case_type") or placeholder.get("case_type"),
        "role": (baseline_case or {}).get("role"),
        "expect": _expect_view((baseline_case or {}).get("expect")),
        "actual": _actual_view(score),
        "passed": None if score is None else bool(score.get("passed")),
        "errors": list((score or {}).get("errors") or []),
        "adjudicate_href": f"/?case={case_id}",
    }


def load_eval_summary(
    *,
    catalog_path: Path | None = None,
    cases_path: Path | None = None,
    scores_path: Path | None = None,
) -> dict[str, Any]:
    catalog = _read_json(catalog_path or CATALOG)
    baseline = load_baseline_document(cases_path)
    cases_by_id = {item["id"]: item for item in baseline.get("cases") or []}
    saved = load_saved_scores(scores_path)
    parse_error = None
    scores_by_id: dict[str, dict[str, Any]] = {}
    if saved and saved.get("_parse_error"):
        parse_error = saved["_parse_error"]
        saved = None
    elif saved:
        scores_by_id = {item["id"]: item for item in saved.get("results") or [] if item.get("id")}

    groups = []
    listed_ids: list[str] = []
    for item in catalog["case_types"]:
        results = []
        for placeholder in item.get("placeholder_cases") or []:
            case_id = placeholder["id"]
            listed_ids.append(case_id)
            results.append(
                _row(
                    case_id=case_id,
                    placeholder=placeholder,
                    baseline_case=cases_by_id.get(case_id),
                    score=scores_by_id.get(case_id),
                )
            )
        groups.append(
            {
                "type": item["id"],
                "title": item["title"],
                "role": item["role"],
                "must_catch": item.get("must_catch"),
                "placeholder_cases": item.get("placeholder_cases") or [],
                "baseline_locked": item["role"] != "smoke",
                "results": results,
                "passed": sum(1 for row in results if row["passed"] is True),
                "failed": sum(1 for row in results if row["passed"] is False),
                "pending": sum(1 for row in results if row["passed"] is None),
                "case_count": len(results),
            }
        )

    extras = [case_id for case_id in cases_by_id if case_id not in listed_ids]
    if extras:
        results = [
            _row(
                case_id=case_id,
                placeholder={"id": case_id},
                baseline_case=cases_by_id[case_id],
                score=scores_by_id.get(case_id),
            )
            for case_id in extras
        ]
        groups.append(
            {
                "type": "unlisted",
                "title": "未列入类型目录的冻结题",
                "role": "unhappy",
                "must_catch": None,
                "placeholder_cases": [],
                "baseline_locked": True,
                "results": results,
                "passed": sum(1 for row in results if row["passed"] is True),
                "failed": sum(1 for row in results if row["passed"] is False),
                "pending": sum(1 for row in results if row["passed"] is None),
                "case_count": len(results),
            }
        )

    def _display_path(path: Path) -> str:
        try:
            return path.resolve().relative_to(ROOT).as_posix()
        except ValueError:
            return path.as_posix()

    all_rows = [row for group in groups for row in group["results"]]
    scored = saved is not None
    passed = sum(1 for row in all_rows if row["passed"] is True)
    failed = sum(1 for row in all_rows if row["passed"] is False)
    summary: dict[str, Any] = {
        "baseline_policy": catalog["baseline_policy"],
        "engine_status": "scored" if scored else "not_scored",
        "results_path": _display_path(scores_path or RESULTS_PATH),
        "scored_at": None if not saved else saved.get("scored_at"),
        "case_count": len(all_rows),
        "passed": passed if scored else None,
        "failed": failed if scored else None,
        "failed_ids": [row["id"] for row in all_rows if row["passed"] is False],
        "groups": groups,
        "llm_routing": routing_status(),
    }
    if parse_error:
        summary["scores_error"] = parse_error
    return summary


def rescore_and_save(*, scores_path: Path | None = None) -> dict[str, Any]:
    """Score the frozen baseline and write only to the candidate results path."""
    destination = scores_path or RESULTS_PATH
    baseline_root = (ROOT / "eval" / "baseline").resolve()
    if destination.resolve() == baseline_root or baseline_root in destination.resolve().parents:
        raise ValueError("跑分结果不得写入 eval/baseline/")
    report = score_baseline()
    write_scores(report, path=destination)
    return load_eval_summary(scores_path=destination)

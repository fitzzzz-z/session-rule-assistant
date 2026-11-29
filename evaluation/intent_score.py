"""Score the non-frozen intent-paraphrase candidate set. Never writes to eval/baseline/."""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from api.handler import adjudicate
from evaluation.metrics import (
    compute_intent_metrics,
    estimate_tokens,
    render_metrics_markdown,
)
from evaluation.score import run_case, write_scores
from orchestrator.llm import call_chat_completion
from orchestrator.routing import routing_status
from tools.refuse import is_one_on_one_hours_question

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE_CASES = ROOT / "eval" / "candidate" / "intent-paraphrases.json"
RESULTS_PATH = ROOT / "eval" / "candidate" / "results" / "intent-scores.json"
METRICS_PATH = ROOT / "eval" / "candidate" / "results" / "intent-metrics.json"
REPORT_PATH = ROOT / "eval" / "candidate" / "results" / "intent-report.md"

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
    "算钱",
    "怎么给我算",
    "课费",
    "怎么结",
    "划掉",
    "消几节",
    "跟我收",
    "怎么跟我收",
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


def _instrument_chat(inner) -> tuple[Any, list[dict[str, Any]]]:
    """Wrap a complete_chat function (or the live client) to record usage and latency."""
    records: list[dict[str, Any]] = []

    def chat(messages: list[dict[str, str]], config: dict[str, Any]) -> str:
        usage_out: dict[str, Any] = {}
        started = time.perf_counter()
        if inner is None:
            text = call_chat_completion(messages, config, usage_out=usage_out)
        else:
            text = inner(messages, config)
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        prompt = "\n".join(str(item.get("content") or "") for item in messages or [])
        reply = text if isinstance(text, str) else ""
        if not usage_out:
            usage_out = {
                "prompt_tokens": estimate_tokens(prompt),
                "completion_tokens": estimate_tokens(reply),
                "source": "estimate",
            }
        records.append(
            {
                "latency_ms": elapsed_ms,
                "usage": dict(usage_out),
                "model": (config or {}).get("model"),
            }
        )
        return text

    return chat, records


def _merge_usage(calls: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not calls:
        return None
    prompt = sum(int((item.get("usage") or {}).get("prompt_tokens") or 0) for item in calls)
    completion = sum(int((item.get("usage") or {}).get("completion_tokens") or 0) for item in calls)
    sources = {(item.get("usage") or {}).get("source") for item in calls}
    source = "api" if sources == {"api"} else ("mixed" if "api" in sources else "estimate")
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "source": source,
        "call_count": len(calls),
        "latency_ms": round(sum(float(item.get("latency_ms") or 0) for item in calls), 3),
    }


def score_intent_cases(
    cases_path: Path | None = None,
    *,
    mode: str = "keyword",
    complete_chat=None,
) -> dict[str, Any]:
    document = load_intent_document(cases_path)
    llm_routing, chat = _routing_mode(mode, complete_chat)
    records: list[dict[str, Any]] = []
    if llm_routing:
        chat, records = _instrument_chat(chat)
    results = []
    for item in document.get("cases") or []:
        before = len(records)
        started = time.perf_counter()
        scored = run_case(item, llm_routing=llm_routing, complete_chat=chat)
        latency_ms = (time.perf_counter() - started) * 1000.0
        question = item.get("question") or ""
        response = scored.get("response") or {}
        trace = response.get("trace") or {}
        routing = trace.get("routing") or {}
        keyword_hit = is_one_on_one_hours_question(question)
        scored["question"] = question
        scored["keyword_hit"] = keyword_hit
        scored["keyword_expected_hit"] = bool(item.get("keyword_expected_hit"))
        scored["routing"] = routing
        scored["expect"] = item.get("expect")
        scored["coverage"] = list(item.get("coverage") or [])
        scored["latency_ms"] = round(latency_ms, 3)
        usage = _merge_usage(records[before:])
        if usage:
            scored["llm_usage"] = usage
        results.append(scored)

    passed = sum(1 for item in results if item["passed"])
    failed_ids = [item["id"] for item in results if not item["passed"]]
    path = cases_path or CANDIDATE_CASES
    try:
        relative = path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        relative = path.as_posix()
    report = {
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
    report["metrics"] = compute_intent_metrics(report)
    return report


def write_intent_report(report: dict[str, Any], path: Path | None = None) -> Path:
    destination = path or REPORT_PATH
    baseline_root = (ROOT / "eval" / "baseline").resolve()
    if destination.resolve() == baseline_root or baseline_root in destination.resolve().parents:
        raise ValueError("候选跑分结果不得写入 eval/baseline/")
    destination.parent.mkdir(parents=True, exist_ok=True)
    metrics = report.get("metrics") or compute_intent_metrics(report)
    scored_at = report.get("scored_at") or datetime.now(ZoneInfo("Asia/Shanghai")).isoformat()
    failed = "、".join(report.get("failed_ids") or []) or "无"
    lines = [
        "# 候选问法对照评测报告（自动生成）",
        "",
        f"- 生成时间（Asia/Shanghai）：{scored_at}",
        f"- 候选集：`{report.get('candidate')}`",
        f"- 模式：`{report.get('mode')}`",
        f"- 通过：{report.get('passed')}/{report.get('case_count')}，失败题号：{failed}",
        "",
        render_metrics_markdown(metrics).rstrip(),
        "",
        "## 说明",
        "",
        "- 本文件由 `python3 eval/candidate/score_intent.py` 写入 `eval/candidate/results/`，不写回 `eval/baseline/`。",
        "- `mock-llm` 只证明报告生成链路与路由接线，不当活模型成绩。",
        "- 活模型对照请在本机配置环境变量后使用 `--mode llm`，由验收官回填；不要把 API Key 写入本文件或仓库。",
        "",
    ]
    destination.write_text("\n".join(lines), encoding="utf-8")
    return destination


def write_intent_metrics(report: dict[str, Any], path: Path | None = None) -> Path:
    destination = path or METRICS_PATH
    baseline_root = (ROOT / "eval" / "baseline").resolve()
    if destination.resolve() == baseline_root or baseline_root in destination.resolve().parents:
        raise ValueError("候选跑分结果不得写入 eval/baseline/")
    destination.parent.mkdir(parents=True, exist_ok=True)
    metrics = report.get("metrics") or compute_intent_metrics(report)
    payload = {
        "candidate": report.get("candidate"),
        "mode": report.get("mode"),
        "scored_at": report.get("scored_at") or datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
        "passed": report.get("passed"),
        "failed": report.get("failed"),
        "failed_ids": report.get("failed_ids"),
        "metrics": metrics,
    }
    destination.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return destination


def write_intent_scores(report: dict[str, Any], path: Path | None = None) -> Path:
    destination = path or RESULTS_PATH
    baseline_root = (ROOT / "eval" / "baseline").resolve()
    if destination.resolve() == baseline_root or baseline_root in destination.resolve().parents:
        raise ValueError("候选跑分结果不得写入 eval/baseline/")
    scored_at = report.get("scored_at") or datetime.now(ZoneInfo("Asia/Shanghai")).isoformat()
    report = dict(report)
    report["scored_at"] = scored_at
    if "metrics" not in report:
        report["metrics"] = compute_intent_metrics(report)
    # Reuse the slim writer, then add candidate-specific fields.
    write_scores(report, path=destination)
    slim = json.loads(destination.read_text(encoding="utf-8"))
    slim["candidate"] = report.get("candidate") or slim.get("baseline")
    slim["mode"] = report.get("mode")
    slim["llm_routing"] = report.get("llm_routing")
    slim["routing_status"] = report.get("routing_status")
    slim["scored_at"] = scored_at
    slim["metrics"] = report["metrics"]
    by_id = {item["id"]: item for item in report.get("results") or []}
    for row in slim.get("results") or []:
        source = by_id.get(row["id"]) or {}
        row["question"] = source.get("question")
        row["keyword_hit"] = source.get("keyword_hit")
        row["keyword_expected_hit"] = source.get("keyword_expected_hit")
        row["routing"] = source.get("routing") or (row.get("trace") or {}).get("routing")
        row["coverage"] = source.get("coverage") or []
        row["latency_ms"] = source.get("latency_ms")
        if source.get("llm_usage"):
            row["llm_usage"] = source.get("llm_usage")
    destination.write_text(json.dumps(slim, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if destination.resolve() == RESULTS_PATH.resolve():
        write_intent_metrics(report)
        write_intent_report(report)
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
                "coverage": list(item.get("coverage") or []),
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
                "latency_ms": None if score is None else score.get("latency_ms"),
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
        "metrics": None if not saved else saved.get("metrics"),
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

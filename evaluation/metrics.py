"""Structured metrics for the candidate intent-eval report.

These numbers describe one scoring run. mock-llm proves the wiring;
it is not a live-model score. Cost figures are estimates, not invoices.
"""

from __future__ import annotations

import math
import os
from typing import Any

REFUSE_KINDS = {"insufficient_evidence", "not_applicable", "ambiguous"}

# Estimated USD per 1 million tokens. Override with
# SESSION_RULE_LLM_INPUT_PRICE_PER_MTOK / SESSION_RULE_LLM_OUTPUT_PRICE_PER_MTOK.
# Rates are snapshots for reporting, not a billing source.
ESTIMATED_RATES_USD_PER_MTOK: dict[str, tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1": (2.00, 8.00),
    "deepseek-chat": (0.28, 0.42),
    "deepseek-reasoner": (0.55, 2.19),
}

DEFAULT_INPUT_RATE = 0.15
DEFAULT_OUTPUT_RATE = 0.60


def _ratio(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    return numerator / denominator


def _round_rate(value: float | None, digits: int = 4) -> float | None:
    if value is None:
        return None
    return round(value, digits)


def percentile(values: list[float], p: float) -> float | None:
    """Nearest-rank percentile. p is in 0-100."""
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = math.ceil((p / 100.0) * len(ordered))
    index = min(len(ordered) - 1, max(0, rank - 1))
    return ordered[index]


def rates_for_model(model: str | None) -> tuple[float, float, str]:
    """Return (input_rate, output_rate, source) in USD per 1M tokens."""
    env_in = os.environ.get("SESSION_RULE_LLM_INPUT_PRICE_PER_MTOK")
    env_out = os.environ.get("SESSION_RULE_LLM_OUTPUT_PRICE_PER_MTOK")
    if env_in and env_out:
        try:
            return float(env_in), float(env_out), "env"
        except ValueError:
            pass
    key = (model or "").strip().lower()
    if key in ESTIMATED_RATES_USD_PER_MTOK:
        left, right = ESTIMATED_RATES_USD_PER_MTOK[key]
        return left, right, f"table:{key}"
    return DEFAULT_INPUT_RATE, DEFAULT_OUTPUT_RATE, "table:default(gpt-4o-mini)"


def estimate_tokens(text: str) -> int:
    """Rough token estimate when the API does not return usage.

    CJK characters are closer to one token each; this is only a fallback.
    """
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 2))


def estimate_cost_usd(
    *,
    prompt_tokens: int,
    completion_tokens: int,
    model: str | None,
) -> tuple[float, str]:
    input_rate, output_rate, source = rates_for_model(model)
    cost = (prompt_tokens / 1_000_000.0) * input_rate + (
        completion_tokens / 1_000_000.0
    ) * output_rate
    return cost, source


def _cite_ids(citations: list[dict[str, Any]] | None) -> list[str]:
    return [item.get("clause_id", "") for item in citations or [] if item.get("clause_id")]


def compute_intent_metrics(report: dict[str, Any]) -> dict[str, Any]:
    """Compute accuracy, refusal recall, citation completeness, latency, cost, fallback."""
    results = list(report.get("results") or [])
    case_count = len(results)
    passed = sum(1 for item in results if item.get("passed"))
    mode = report.get("mode") or "keyword"

    should_refuse = 0
    refused_correctly = 0
    exact_refuse = 0
    required_citations = 0
    found_citations = 0
    fallbacks = 0
    routing_requested = 0
    latencies: list[float] = []
    prompt_tokens = 0
    completion_tokens = 0
    llm_calls = 0
    usage_from_api = 0
    models: set[str] = set()

    for item in results:
        expect = item.get("expect") or {}
        response = item.get("response") or {}
        verdict = response.get("verdict") or item.get("verdict") or {}
        trace = response.get("trace") or item.get("trace") or {}
        routing = item.get("routing") or trace.get("routing") or {}
        kind = verdict.get("kind")
        expected_kind = expect.get("verdict_kind")
        if expect.get("refuse_applies") or expected_kind in REFUSE_KINDS:
            should_refuse += 1
            if kind in REFUSE_KINDS:
                refused_correctly += 1
            if kind == expected_kind:
                exact_refuse += 1

        citations = response.get("citations") or item.get("citations") or []
        used = _cite_ids(trace.get("clauses_used"))
        got = _cite_ids(citations)
        for citation in expect.get("citations_required") or []:
            required_citations += 1
            clause_id = citation.get("clause_id")
            version = citation.get("version")
            versions = {c.get("version") for c in citations if c.get("clause_id") == clause_id}
            if clause_id in got and clause_id in used and (version is None or version in versions):
                found_citations += 1

        latency = item.get("latency_ms")
        if isinstance(latency, (int, float)):
            latencies.append(float(latency))

        if routing.get("enabled") or mode in {"mock-llm", "llm", "mock", "on"}:
            routing_requested += 1
            if routing.get("source") == "fallback":
                fallbacks += 1
        model = routing.get("model")
        if model:
            models.add(str(model))

        usage = item.get("llm_usage") or {}
        if usage:
            llm_calls += 1
            prompt_tokens += int(usage.get("prompt_tokens") or 0)
            completion_tokens += int(usage.get("completion_tokens") or 0)
            if usage.get("source") == "api":
                usage_from_api += 1

    p95 = percentile(latencies, 95)
    mean = (sum(latencies) / len(latencies)) if latencies else None
    model_name = next(iter(models)) if len(models) == 1 else (sorted(models)[0] if models else None)
    if mode in {"mock-llm", "mock"}:
        model_name = "mock-llm"
    if mode in {"keyword", "off"}:
        cost = 0.0
        cost_note = "关键词路径不调用模型，成本记 0。"
        cost_source = "not_applicable"
        fallback_rate = None
        fallback_note = "未启用 LLM 路由，失败回退率不适用。"
    elif mode in {"mock-llm", "mock"}:
        cost = 0.0
        cost_note = "mock-llm 只证明接线，不当活模型成绩，成本记 0。"
        cost_source = "mock"
        fallback_rate = _ratio(fallbacks, routing_requested or case_count)
        fallback_note = "mock-llm 路径的回退次数 / 启用路由的题数。"
    else:
        cost, cost_source = estimate_cost_usd(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            model=model_name,
        )
        per_case = (cost / case_count) if case_count else 0.0
        cost_note = (
            f"估算成本，不是账单。口径来源 {cost_source}。"
            f" 可用 SESSION_RULE_LLM_INPUT_PRICE_PER_MTOK 与 "
            f"SESSION_RULE_LLM_OUTPUT_PRICE_PER_MTOK 覆盖。"
        )
        fallback_rate = _ratio(fallbacks, routing_requested or case_count)
        fallback_note = "LLM 路由失败并回退到关键词的题数 / 启用路由的题数。"
        # keep per_case for later
        _ = per_case

    per_case_cost = (cost / case_count) if case_count and mode not in {"keyword", "off", "mock-llm", "mock"} else 0.0
    if mode in {"keyword", "off", "mock-llm", "mock"}:
        per_case_cost = 0.0

    return {
        "mode": mode,
        "case_count": case_count,
        "passed": passed,
        "failed": case_count - passed,
        "accuracy": _round_rate(_ratio(passed, case_count)),
        "accuracy_definition": "通过题数 / 候选题数。通过指裁决、引用与依据链均命中该题期望。",
        "refusal_recall": _round_rate(_ratio(refused_correctly, should_refuse)),
        "refusal_recall_definition": (
            "应拒答题中，实际结论为 insufficient_evidence / not_applicable / ambiguous 的比例，"
            "即没有给出扣课数字。应拒答 = expect.refuse_applies 或期望 kind 属于这三类。"
            "关键词漏判循环课意图时，仍可能因缺 planned_hours 走到 evidence，"
            "召回率为 1 不代表 kind 已命中；精确 kind 见 refusal_recall_exact_kind。"
        ),
        "refusal_should": should_refuse,
        "refusal_caught": refused_correctly,
        "refusal_recall_exact_kind": _round_rate(_ratio(exact_refuse, should_refuse)),
        "refusal_exact_kind_caught": exact_refuse,
        "citation_completeness": _round_rate(_ratio(found_citations, required_citations)),
        "citation_completeness_definition": (
            "必引条款中，同时出现在 citations（含期望版本）与 trace.clauses_used 的比例。"
        ),
        "citations_required": required_citations,
        "citations_found": found_citations,
        "latency_ms": {
            "p95": None if p95 is None else round(p95, 3),
            "mean": None if mean is None else round(mean, 3),
            "max": None if not latencies else round(max(latencies), 3),
            "min": None if not latencies else round(min(latencies), 3),
            "n": len(latencies),
            "definition": "单题端到端裁决墙钟时间（含路由与工具），毫秒。P95 用 nearest-rank。",
        },
        "cost_usd": {
            "total_estimated": round(cost, 8),
            "per_case_estimated": round(per_case_cost, 8),
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "llm_calls": llm_calls,
            "usage_from_api": usage_from_api,
            "model": model_name,
            "rate_source": cost_source,
            "note": cost_note,
        },
        "fallback_rate": _round_rate(fallback_rate) if fallback_rate is not None else None,
        "fallback_count": fallbacks,
        "fallback_denominator": routing_requested,
        "fallback_definition": fallback_note,
        "live_model_score": mode == "llm",
        "note": (
            "mock-llm 只证明报告生成与路由接线，不得当作活模型成绩。"
            if mode in {"mock-llm", "mock"}
            else (
                "关键词路径是默认硬定性，部分口语化循环课问法预计失败。"
                if mode in {"keyword", "off"}
                else "活模型对照结果。密钥不得写入报告或仓库。"
            )
        ),
    }


def render_metrics_markdown(metrics: dict[str, Any], *, heading: str | None = None) -> str:
    """Render a compact markdown section for the structured report."""
    title = heading or f"结构化指标（mode={metrics.get('mode')}）"
    latency = metrics.get("latency_ms") or {}
    cost = metrics.get("cost_usd") or {}
    fallback = metrics.get("fallback_rate")
    fallback_text = "不适用" if fallback is None else f"{fallback:.4f}"
    accuracy = metrics.get("accuracy")
    refusal = metrics.get("refusal_recall")
    citation = metrics.get("citation_completeness")

    def fmt(value: float | None) -> str:
        return "n/a" if value is None else f"{value:.4f}"

    lines = [
        f"## {title}",
        "",
        f"- 模式：`{metrics.get('mode')}`；题数 {metrics.get('case_count')}；"
        f"通过 {metrics.get('passed')}；失败 {metrics.get('failed')}",
        f"- 准确率：{fmt(accuracy)}（{metrics.get('passed')}/{metrics.get('case_count')}）",
        f"- 拒答召回率：{fmt(refusal)}（{metrics.get('refusal_caught')}/{metrics.get('refusal_should')}；"
        f"精确 kind {fmt(metrics.get('refusal_recall_exact_kind'))}，"
        f"{metrics.get('refusal_exact_kind_caught')}/{metrics.get('refusal_should')}）",
        f"- 条款引用完整率：{fmt(citation)}（{metrics.get('citations_found')}/{metrics.get('citations_required')}）",
        f"- P95 延迟：{latency.get('p95')} ms（mean={latency.get('mean')}，max={latency.get('max')}，n={latency.get('n')}）",
        (
            f"- 估算成本：合计 {cost.get('total_estimated')} USD，"
            f"单次 {cost.get('per_case_estimated')} USD"
            f"（prompt_tokens={cost.get('prompt_tokens')}，"
            f"completion_tokens={cost.get('completion_tokens')}，"
            f"model={cost.get('model') or 'n/a'}，口径={cost.get('rate_source')}）"
        ),
        (
            f"- 失败回退率：{fallback_text}"
            f"（{metrics.get('fallback_count')}/{metrics.get('fallback_denominator')}）"
        ),
        f"- 说明：{metrics.get('note')}",
        "",
    ]
    return "\n".join(lines)

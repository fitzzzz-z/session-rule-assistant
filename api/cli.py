"""Command-line entry that uses the same handler as the web UI."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from api.handler import adjudicate
from evaluation.intent_score import score_intent_cases, write_intent_scores
from evaluation.score import score_baseline, write_scores
from evaluation.summary import load_eval_summary
from orchestrator.routing import load_dotenv
from tools.calculate import CalculateTool
from tools.refuse import RefuseTool
from tools.retrieve import RetrieveTool


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="课次规则助手 CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    adj = sub.add_parser("adjudicate", help="提交一次裁决请求")
    adj.add_argument("--question", required=True)
    adj.add_argument("--case", help="指向合成本案 JSON 的路径")
    adj.add_argument("--candidates", help="指向多条候选课次 JSON 数组的路径")
    adj.add_argument(
        "--llm-routing",
        choices=["on", "off"],
        default=None,
        help="覆盖环境变量 SESSION_RULE_LLM_ROUTING；默认跟随环境",
    )

    calc = sub.add_parser("calculate", help="按硬规则计算时长档位、有效课消与是否扣课")
    calc.add_argument("--case", required=True, help="指向合成本案 JSON 的路径")

    ref = sub.add_parser("refuse", help="按硬规则检查证据不足、不适用或歧义")
    ref.add_argument("--question", default="", help="问题文本；也可写在本案 JSON 里")
    ref.add_argument("--case", help="指向合成本案 JSON 的路径")
    ref.add_argument("--candidates", help="指向多条候选课次 JSON 数组的路径")

    ret = sub.add_parser("retrieve", help="从现行条款包检索可引用条款，不得撰造编号")
    ret.add_argument("--question", default="", help="问题文本；也可写在本案 JSON 里")
    ret.add_argument("--case", help="指向合成本案 JSON 的路径")
    ret.add_argument("--candidates", help="指向多条候选课次 JSON 数组的路径")

    sub.add_parser("eval-summary", help="打印评测汇总（对照冻结基线与候选跑分，不写回基线）")
    sub.add_parser("score-baseline", help="对冻结基线 18 题跑端到端裁决并打分（默认关闭 LLM）")
    intent = sub.add_parser("score-intent", help="对循环课问句候选集独立跑分（不写回基线）")
    intent.add_argument("--mode", choices=["keyword", "mock-llm", "llm"], default="keyword")
    return parser


def _load_json(path: str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_request_payload(
    case_path: str | None,
    *,
    question: str | None = None,
    candidates_path: str | None = None,
) -> dict[str, Any]:
    """Accept a raw case, or a wrapped {question, case, candidates} fixture."""
    payload: dict[str, Any] = {}
    if case_path:
        raw = _load_json(case_path)
        if isinstance(raw, dict) and (
            "case" in raw or "candidates" in raw or "question" in raw
        ) and "segments" not in raw and "status" not in raw:
            payload = dict(raw)
        else:
            payload["case"] = raw
    if question:
        payload["question"] = question
    if candidates_path:
        payload["candidates"] = _load_json(candidates_path)
    return payload


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    args = _build_parser().parse_args(argv)
    if args.cmd == "eval-summary":
        json.dump(load_eval_summary(), sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write(chr(10))
        return 0

    if args.cmd == "calculate":
        payload = load_request_payload(args.case)
        result = CalculateTool().evaluate(payload.get("case"))
        json.dump(result.to_dict(), sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write(chr(10))
        return 0 if result.ok else 2

    if args.cmd == "refuse":
        payload = load_request_payload(
            args.case,
            question=args.question or None,
            candidates_path=args.candidates,
        )
        result = RefuseTool().inspect(
            question=payload.get("question"),
            case=payload.get("case"),
            candidates=payload.get("candidates"),
        )
        json.dump(result.to_dict(), sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write(chr(10))
        return 0

    if args.cmd == "retrieve":
        payload = load_request_payload(
            args.case,
            question=args.question or None,
            candidates_path=args.candidates,
        )
        result = RetrieveTool().retrieve(
            question=payload.get("question"),
            case=payload.get("case"),
            candidates=payload.get("candidates"),
        )
        json.dump(result.to_dict(), sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write(chr(10))
        return 0 if result.ok else 2

    if args.cmd == "score-baseline":
        report = score_baseline(llm_routing=False)
        path = write_scores(report)
        summary = {
            "passed": report["passed"],
            "failed": report["failed"],
            "case_count": report["case_count"],
            "failed_ids": report["failed_ids"],
            "results_path": str(path),
        }
        json.dump(summary, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write(chr(10))
        return 0 if report["failed"] == 0 else 1

    if args.cmd == "score-intent":
        report = score_intent_cases(mode=args.mode)
        path = write_intent_scores(report)
        summary = {
            "mode": report["mode"],
            "passed": report["passed"],
            "failed": report["failed"],
            "case_count": report["case_count"],
            "failed_ids": report["failed_ids"],
            "results_path": str(path),
        }
        json.dump(summary, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write(chr(10))
        return 0 if report["failed"] == 0 else 1

    payload = {"question": args.question, "meta": {"client": "cli"}}
    if getattr(args, "llm_routing", None) is not None:
        payload["meta"]["llm_routing"] = args.llm_routing
    if args.case:
        loaded = load_request_payload(args.case)
        if "case" in loaded:
            payload["case"] = loaded["case"]
        if "candidates" in loaded and "candidates" not in payload:
            payload["candidates"] = loaded["candidates"]
    if args.candidates:
        payload["candidates"] = _load_json(args.candidates)
    result = adjudicate(payload)
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write(chr(10))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

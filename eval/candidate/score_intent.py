#!/usr/bin/env python3
"""Score the non-frozen intent paraphrase set. Writes only to eval/candidate/results/."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation.intent_score import (  # noqa: E402
    METRICS_PATH,
    REPORT_PATH,
    score_intent_cases,
    write_intent_scores,
)
from evaluation.metrics import render_metrics_markdown  # noqa: E402
from orchestrator.routing import load_dotenv  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="对循环课问句候选集独立跑分（不写回基线）")
    parser.add_argument(
        "--mode",
        choices=["keyword", "mock-llm", "llm"],
        default="keyword",
        help="keyword：关 LLM；mock-llm：用确定性 mock；llm：用环境变量中的可选密钥",
    )
    args = parser.parse_args(argv)
    if args.mode == "llm":
        load_dotenv()
    report = score_intent_cases(mode=args.mode)
    path = write_intent_scores(report)
    print(
        f"候选问法评测（{report['mode']}）：{report['passed']}/{report['case_count']} 通过，失败 {report['failed']}。"
    )
    if report["failed_ids"]:
        print("失败题号：" + "、".join(report["failed_ids"]))
        for item in report["results"]:
            if item["passed"]:
                continue
            print(f"- {item['id']}")
            for error in item["errors"]:
                print(f"  {error}")
    print(f"跑分结果写入 {path.relative_to(ROOT).as_posix()}（不写回基线目录）。")
    metrics = report.get("metrics") or {}
    print(render_metrics_markdown(metrics).rstrip())
    print(f"结构化指标写入 {METRICS_PATH.relative_to(ROOT).as_posix()}")
    print(f"结构化报告写入 {REPORT_PATH.relative_to(ROOT).as_posix()}")
    # Also emit a compact JSON line so a later live run can be diffed mechanically.
    print("METRICS_JSON=" + json.dumps(metrics, ensure_ascii=False, sort_keys=True))
    if args.mode == "keyword" and report["failed"]:
        print("关键词路径下部分改写题失败是预期现象；可用 --mode mock-llm 查看路由层能否打中。")
    if args.mode == "mock-llm":
        print("mock-llm 只证明接线与报告生成链路，不当活模型成绩。")
    if args.mode == "llm":
        print("活模型对照完成。请确认报告中不含 API Key，也不要把 .env 提交进仓库。")
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Score the non-frozen intent paraphrase set. Writes only to eval/candidate/results/."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation.intent_score import score_intent_cases, write_intent_scores  # noqa: E402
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
    if args.mode == "keyword" and report["failed"]:
        print("关键词路径下部分改写题失败是预期现象；可用 --mode mock-llm 查看路由层能否打中。")
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

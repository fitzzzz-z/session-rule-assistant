"""Command-line entry that uses the same handler as the web UI."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from api.handler import adjudicate
from evaluation.summary import load_eval_summary


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="课次规则助手 CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    adj = sub.add_parser("adjudicate", help="提交一次裁决请求")
    adj.add_argument("--question", required=True)
    adj.add_argument("--case", help="指向合成本案 JSON 的路径")
    adj.add_argument("--candidates", help="指向多条候选课次 JSON 数组的路径")

    sub.add_parser("eval-summary", help="打印评测类型占位汇总")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.cmd == "eval-summary":
        json.dump(load_eval_summary(), sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
        return 0

    payload = {"question": args.question, "meta": {"client": "cli"}}
    if args.case:
        payload["case"] = json.loads(Path(args.case).read_text(encoding="utf-8"))
    if args.candidates:
        payload["candidates"] = json.loads(Path(args.candidates).read_text(encoding="utf-8"))
    result = adjudicate(payload)
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""End-to-end score of adjudicate() against the frozen baseline.

Writes the report to eval/candidate/results/e2e-scores.json, never into this directory.
Does not modify cases.json.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation.score import score_baseline, write_scores  # noqa: E402


def main() -> int:
    report = score_baseline()
    path = write_scores(report)
    print(
        f"端到端评测：{report['passed']}/{report['case_count']} 通过，失败 {report['failed']}。"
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
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

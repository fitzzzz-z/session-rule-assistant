#!/usr/bin/env python3
"""Re-check a case file's expected conclusions against calculate/refuse hard rules.

This is not a scorer for the (still unimplemented) orchestrator. It only verifies
that expected verdicts match the already-accepted hard rules.
Refusal cases are judged by refuse; calculate output is not allowed to override
them, including a non-null hours field when ok is False.

Default file is pending-freeze.json. To check the frozen baseline:

    python3 eval/baseline/check_baseline.py
    python3 eval/candidate/check_pending_freeze.py --cases eval/baseline/cases.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation.examples import load_case  # noqa: E402
from tools.calculate import CalculateTool  # noqa: E402
from tools.pack import clause_by_id  # noqa: E402
from tools.refuse import RefuseTool  # noqa: E402

PENDING = Path(__file__).with_name("pending-freeze.json")
PACK_IDS = set(clause_by_id())


def _same_number(left: Any, right: Any) -> bool:
    if left is None or right is None:
        return left is None and right is None
    return float(left) == float(right)


def _cite_ids(citations: list[dict[str, str]]) -> set[str]:
    return {item["clause_id"] for item in citations}


def check_case(item: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    cid = item["id"]
    expect = item["expect"]
    fixture_name = Path(item["fixture"]).name
    file_question, case, candidates = load_case(fixture_name)
    question = item.get("question") or file_question

    refuse = RefuseTool().inspect(question=question, case=case, candidates=candidates)
    calc = CalculateTool().evaluate(case) if case is not None else None

    if bool(refuse.data["applies"]) != bool(expect["refuse_applies"]):
        errors.append(
            f"refuse.applies={refuse.data['applies']!r}, expected {expect['refuse_applies']!r}"
        )

    if expect["refuse_applies"]:
        if refuse.data.get("kind") != expect["verdict_kind"]:
            errors.append(
                f"refuse.kind={refuse.data.get('kind')!r}, expected {expect['verdict_kind']!r}"
            )
        if refuse.data.get("anomaly") != expect.get("anomaly"):
            errors.append(
                f"refuse.anomaly={refuse.data.get('anomaly')!r}, expected {expect.get('anomaly')!r}"
            )
        if list(refuse.data.get("missing_fields") or []) != list(expect.get("missing_fields") or []):
            errors.append(
                f"missing_fields={refuse.data.get('missing_fields')!r}, expected {expect.get('missing_fields')!r}"
            )
        if list(refuse.data.get("conflicts") or []) != list(expect.get("conflicts") or []):
            errors.append(
                f"conflicts={refuse.data.get('conflicts')!r}, expected {expect.get('conflicts')!r}"
            )
        if list(refuse.data.get("ambiguities") or []) != list(expect.get("ambiguities") or []):
            errors.append(
                f"ambiguities={refuse.data.get('ambiguities')!r}, expected {expect.get('ambiguities')!r}"
            )
        if expect.get("hours") is not None:
            errors.append("拒答题的预期 hours 必须为空，不能沿用 calculate 的部分结果")
        got_ids = _cite_ids(refuse.citations)
        for citation in expect.get("citations_required") or []:
            if citation["clause_id"] not in got_ids:
                errors.append(f"refuse 未引用必引条款 {citation['clause_id']}")
            else:
                versions = {c["version"] for c in refuse.citations if c["clause_id"] == citation["clause_id"]}
                if citation["version"] not in versions:
                    errors.append(
                        f"{citation['clause_id']} 版本是 {sorted(versions)}，预期 {citation['version']}"
                    )
        for forbidden in expect.get("citations_forbidden") or []:
            if forbidden in got_ids or forbidden in (refuse.reason or ""):
                errors.append(f"refuse 出现了禁止的条款编号 {forbidden}")
        for clause_id in got_ids:
            if clause_id not in PACK_IDS:
                errors.append(f"refuse 引用了条款包中不存在的编号 {clause_id}")
    else:
        if calc is None:
            errors.append("可计算题缺少本案输入，无法调用 calculate")
            return errors
        if not calc.ok:
            errors.append(f"calculate 失败：{calc.reason}")
        derived_kind = None
        if calc.data.get("should_deduct") is True:
            derived_kind = "deduct"
        elif calc.data.get("should_deduct") is False:
            derived_kind = "no_deduct"
        if derived_kind != expect["verdict_kind"]:
            errors.append(f"由 should_deduct 得到 {derived_kind!r}，预期 {expect['verdict_kind']!r}")
        if calc.data.get("should_deduct") != expect.get("should_deduct"):
            errors.append(
                f"should_deduct={calc.data.get('should_deduct')!r}, expected {expect.get('should_deduct')!r}"
            )
        for field in ("hours", "planned_hours", "duration_hours"):
            if not _same_number(calc.data.get(field), expect.get(field)):
                errors.append(f"{field}={calc.data.get(field)!r}, expected {expect.get(field)!r}")
        if calc.data.get("priority_source") != expect.get("priority_source"):
            errors.append(
                f"priority_source={calc.data.get('priority_source')!r}, expected {expect.get('priority_source')!r}"
            )
        if calc.data.get("anomaly") != expect.get("anomaly"):
            errors.append(f"anomaly={calc.data.get('anomaly')!r}, expected {expect.get('anomaly')!r}")
        got_ids = _cite_ids(calc.citations)
        for citation in expect.get("citations_required") or []:
            if citation["clause_id"] not in got_ids:
                errors.append(f"calculate 未引用必引条款 {citation['clause_id']}")
        for forbidden in expect.get("citations_forbidden") or []:
            if forbidden in got_ids:
                errors.append(f"calculate 出现了禁止的条款编号 {forbidden}")
        for clause_id in got_ids:
            if clause_id not in PACK_IDS:
                errors.append(f"calculate 引用了条款包中不存在的编号 {clause_id}")

    return [f"{cid}: {message}" for message in errors]


def check_file(path: Path, label: str | None = None) -> int:
    payload = json.loads(path.read_text(encoding="utf-8"))
    errors: list[str] = []
    for item in payload["cases"]:
        errors.extend(check_case(item))
    name = label or path.as_posix()
    if errors:
        print(f"{name} 与硬规则不一致：")
        for message in errors:
            print(f"- {message}")
        return 1
    print(f"{name} 与硬规则一致：{len(payload['cases'])} 题。")
    return 0


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="用 calculate/refuse 硬规则复核评测期望")
    parser.add_argument(
        "--cases",
        type=Path,
        default=PENDING,
        help="含 cases 数组的 JSON（默认本目录 pending-freeze.json）",
    )
    parser.add_argument("--label", default=None, help="报告里使用的名称")
    args = parser.parse_args(argv)
    path = args.cases if args.cases.is_absolute() else (ROOT / args.cases)
    return check_file(path, label=args.label or path.as_posix())


if __name__ == "__main__":
    raise SystemExit(main())

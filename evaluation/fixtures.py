"""Read-only catalog of synthetic fixtures and frozen baseline cases for the bench UI."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from evaluation.intent_score import load_intent_document
from evaluation.summary import load_baseline_document
from evaluation.examples import EXAMPLES, load_case

def _safe_example_name(file: str) -> str:
    # Reject any path-shaped value; only a bare examples/ filename is allowed.
    if not file or file != Path(file).name or file in {".", ".."}:
        raise ValueError("只允许合成案例目录中的文件名")
    if not file.endswith(".json"):
        raise ValueError("合成案例必须是 .json 文件")
    return file


def _resolved_example(file: str) -> Path:
    name = _safe_example_name(file)
    path = (EXAMPLES / name).resolve()
    examples_root = EXAMPLES.resolve()
    if examples_root not in path.parents and path != examples_root:
        raise ValueError("只允许合成案例目录中的文件")
    if not path.is_file():
        raise FileNotFoundError(f"找不到合成案例 {name}")
    return path


def _payload_for_file(file: str) -> dict[str, Any]:
    name = _resolved_example(file).name
    question, case, candidates = load_case(name)
    return {
        "file": name,
        "question": question,
        "case": case,
        "candidates": candidates,
    }


def load_fixture(*, case_id: str | None = None, file: str | None = None) -> dict[str, Any]:
    """Load a frozen baseline case or a synthetic example. Never reads outside examples/."""
    case_id = (case_id or "").strip() or None
    file = (file or "").strip() or None
    if not case_id and not file:
        raise ValueError("需要提供 id 或 file")

    if case_id:
        baseline = load_baseline_document()
        match = next((item for item in baseline.get("cases") or [] if item.get("id") == case_id), None)
        source = "baseline"
        if match is None:
            intent = load_intent_document()
            match = next((item for item in intent.get("cases") or [] if item.get("id") == case_id), None)
            source = "intent_candidate"
        if match is None:
            raise FileNotFoundError(f"找不到案例 {case_id}")
        fixture_name = Path(match["fixture"]).name
        payload = _payload_for_file(fixture_name)
        question = match.get("question") or payload.get("question")
        return {
            "id": case_id,
            "title": match.get("title"),
            "case_type": match.get("case_type"),
            "role": match.get("role") or source,
            "fixture": match.get("fixture"),
            "file": fixture_name,
            "question": question,
            "case": payload.get("case"),
            "candidates": payload.get("candidates"),
            "case_highlights": match.get("case_highlights") or {},
            "source": source,
        }

    payload = _payload_for_file(file or "")
    _resolved_example(payload["file"])
    return {
        "id": None,
        "title": payload["file"],
        "case_type": None,
        "role": None,
        "fixture": f"data/synthetic/examples/{payload['file']}",
        "file": payload["file"],
        "question": payload.get("question"),
        "case": payload.get("case"),
        "candidates": payload.get("candidates"),
        "case_highlights": {},
        "source": "example",
    }


def list_fixtures() -> dict[str, Any]:
    baseline = load_baseline_document()
    used_files: set[str] = set()
    baseline_cases = []
    for item in baseline.get("cases") or []:
        fixture_name = Path(item["fixture"]).name
        used_files.add(fixture_name)
        payload = _payload_for_file(fixture_name)
        baseline_cases.append(
            {
                "id": item["id"],
                "title": item.get("title"),
                "case_type": item.get("case_type"),
                "role": item.get("role"),
                "fixture": item.get("fixture"),
                "file": fixture_name,
                "question": item.get("question") or payload.get("question"),
                "case": payload.get("case"),
                "candidates": payload.get("candidates"),
                "source": "baseline",
            }
        )

    extra_examples = []
    for path in sorted(EXAMPLES.glob("*.json")):
        if path.name in used_files:
            continue
        payload = _payload_for_file(path.name)
        extra_examples.append(
            {
                "id": None,
                "title": path.stem,
                "case_type": None,
                "role": None,
                "fixture": f"data/synthetic/examples/{path.name}",
                "file": path.name,
                "question": payload.get("question"),
                "case": payload.get("case"),
                "candidates": payload.get("candidates"),
                "source": "example",
            }
        )

    intent_candidates = []
    for item in load_intent_document().get("cases") or []:
        fixture_name = Path(item["fixture"]).name
        payload = _payload_for_file(fixture_name)
        intent_candidates.append(
            {
                "id": item["id"],
                "title": item.get("title"),
                "case_type": item.get("case_type"),
                "role": "candidate",
                "fixture": item.get("fixture"),
                "file": fixture_name,
                "question": item.get("question") or payload.get("question"),
                "case": payload.get("case"),
                "candidates": payload.get("candidates"),
                "source": "intent_candidate",
                "keyword_expected_hit": bool(item.get("keyword_expected_hit")),
                "notes": item.get("notes"),
            }
        )

    return {
        "baseline_cases": baseline_cases,
        "extra_examples": extra_examples,
        "intent_candidates": intent_candidates,
    }



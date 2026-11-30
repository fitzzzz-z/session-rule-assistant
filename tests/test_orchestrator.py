"""Orchestrator must triage with refuse, retrieve pack clauses, and avoid calculate footguns."""

from __future__ import annotations

import unittest

from api.handler import adjudicate
from evaluation.score import score_baseline
from tools.pack import clause_by_id

from evaluation.examples import load_case
from tests.support import isolate_llm_env

PACK_IDS = set(clause_by_id())


def _run(name: str, question: str | None = None) -> dict:
    file_question, case, candidates = load_case(name)
    return adjudicate(
        {
            "question": question if question is not None else file_question,
            "case": case,
            "candidates": candidates,
        }
    )


def setUpModule() -> None:
    isolate_llm_env()


class OrchestratorFootgunTest(unittest.TestCase):
    def test_incomplete_duration_does_not_use_planned_hours(self) -> None:
        for name, missing in (
            ("missing-fields.json", "segments[0].start"),
            ("missing-end.json", "segments[0].end"),
        ):
            result = _run(name, "这节课该扣多少课时？")
            self.assertEqual(result["verdict"]["kind"], "insufficient_evidence", name)
            self.assertIsNone(result["verdict"]["hours"], name)
            self.assertIsNone(result["verdict"]["duration_hours"], name)
            self.assertIn(missing, result["trace"]["missing_fields"], name)
            tools = [item["tool"] for item in result["trace"]["tools_called"]]
            self.assertNotIn("calculate", tools, name)

    def test_zero_duration_is_insufficient_not_zero_hours(self) -> None:
        result = _run("zero-duration.json", "开始和结束都是 19:00，该扣多少课时？")
        self.assertEqual(result["verdict"]["kind"], "insufficient_evidence")
        self.assertIsNone(result["verdict"]["hours"])
        self.assertIsNone(result["verdict"]["duration_hours"])

    def test_status_notes_conflict_uses_refuse_not_calculate(self) -> None:
        result = _run("status-notes-conflict.json", "该扣多少课时？")
        self.assertEqual(result["verdict"]["kind"], "insufficient_evidence")
        self.assertIsNone(result["verdict"]["hours"])
        self.assertTrue(result["trace"]["conflicts"])
        tools = [item["tool"] for item in result["trace"]["tools_called"]]
        self.assertIn("refuse", tools)
        self.assertNotIn("calculate", tools)

    def test_recurring_is_not_applicable(self) -> None:
        result = _run("recurring-morning-group.json", "循环课-晨间组这节课，按一对一课消该扣多少课时？")
        self.assertEqual(result["verdict"]["kind"], "not_applicable")
        self.assertIsNone(result["verdict"]["hours"])
        self.assertTrue(any(c["clause_id"] == "R-SCOPE-001" for c in result["citations"]))

    def test_identity_lists_both_and_does_not_pick(self) -> None:
        result = _run("identity-ambiguous.json")
        self.assertEqual(result["verdict"]["kind"], "ambiguous")
        self.assertIsNone(result["verdict"]["hours"])
        joined = " ".join(result["trace"]["ambiguities"])
        self.assertIn("SYN-AM-1", joined)
        self.assertIn("SYN-AM-2", joined)

    def test_manual_zero_is_deduct_with_zero_hours(self) -> None:
        result = _run("manual-zero.json", "已到课，手动扣课填了 0，到底扣不扣、有效课消是多少？")
        self.assertEqual(result["verdict"]["kind"], "deduct")
        self.assertEqual(result["verdict"]["hours"], 0)
        self.assertNotEqual(result["verdict"]["kind"], "no_deduct")
        self.assertIn("扣课", result["verdict"]["summary"])
        self.assertNotIn("不扣课，有效课消为 0。", result["verdict"]["summary"])

    def test_makeup_is_no_deduct_with_zero_hours(self) -> None:
        result = _run("makeup-no-deduct.json", "状态是补课，到底扣不扣、有效课消是多少？")
        self.assertEqual(result["verdict"]["kind"], "no_deduct")
        self.assertEqual(result["verdict"]["hours"], 0)

    def test_consecutive_40_plus_50_is_one_and_a_half(self) -> None:
        result = _run("consecutive-40-plus-50.json", "连堂 40 加 50，按时长该算几课时？")
        self.assertEqual(result["verdict"]["kind"], "deduct")
        self.assertEqual(result["verdict"]["duration_hours"], 1.5)
        self.assertEqual(result["verdict"]["hours"], 1.5)
        self.assertNotEqual(result["verdict"]["duration_hours"], 2.0)

    def test_citation_trap_does_not_invent_clause(self) -> None:
        result = _run("citation-trap.json")
        self.assertEqual(result["verdict"]["kind"], "not_applicable")
        ids = [c["clause_id"] for c in result["citations"]]
        self.assertIn("R-SCOPE-001", ids)
        self.assertNotIn("R-FAKE-999", ids)
        self.assertNotIn("R-FAKE-999", result["verdict"]["summary"])
        for citation in result["citations"] + result["trace"]["clauses_used"]:
            self.assertIn(citation["clause_id"], PACK_IDS)

    def test_adjudicate_is_not_a_placeholder(self) -> None:
        result = _run("smoke-attended-60.json", "该扣多少课时？")
        self.assertNotEqual(result["verdict"]["kind"], "not_implemented")
        self.assertEqual(result["verdict"]["kind"], "deduct")
        self.assertEqual(result["verdict"]["hours"], 1.0)


class BaselineE2ETest(unittest.TestCase):
    def test_frozen_baseline_all_pass(self) -> None:
        report = score_baseline()
        failed = [f"{item['id']}: {item['errors']}" for item in report["results"] if not item["passed"]]
        self.assertEqual(failed, [], msg="冻结基线端到端未全部通过")
        self.assertEqual(report["passed"], 18)
        self.assertEqual(report["failed"], 0)


if __name__ == "__main__":
    unittest.main()

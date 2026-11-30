"""Hard-rule tests for tools.refuse. Synthetic fixtures only."""

from __future__ import annotations

import unittest

from tools.pack import clause_by_id
from tools.refuse import RefuseTool, is_one_on_one_hours_question

from evaluation.examples import load_case
from tests.support import isolate_llm_env

PACK_IDS = set(clause_by_id())


def setUpModule() -> None:
    isolate_llm_env()


class RefuseFixturesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tool = RefuseTool()

    def _inspect(self, name: str, question: str | None = None):
        file_question, case, candidates = load_case(name)
        return self.tool.inspect(
            question=question if question is not None else file_question,
            case=case,
            candidates=candidates,
        )

    def _assert_pack_citations(self, result) -> None:
        for citation in result.citations:
            self.assertIn(citation["clause_id"], PACK_IDS)
            self.assertNotEqual(citation["clause_id"], "R-FAKE-999")

    def test_missing_start_is_insufficient_evidence(self) -> None:
        result = self._inspect("missing-fields.json", "这节课扣多少课时？")
        self.assertTrue(result.data["applies"])
        self.assertEqual(result.data["kind"], "insufficient_evidence")
        self.assertIn("segments[0].start", result.data["missing_fields"])
        self._assert_pack_citations(result)

    def test_missing_end_is_insufficient_evidence(self) -> None:
        result = self._inspect("missing-end.json", "这节课扣多少课时？")
        self.assertTrue(result.data["applies"])
        self.assertEqual(result.data["kind"], "insufficient_evidence")
        self.assertIn("segments[0].end", result.data["missing_fields"])
        self.assertTrue(any(c["clause_id"] == "R-DUR-003" for c in result.citations))

    def test_zero_duration_is_insufficient_evidence(self) -> None:
        result = self._inspect("zero-duration.json", "这节课扣多少课时？")
        self.assertTrue(result.data["applies"])
        self.assertEqual(result.data["kind"], "insufficient_evidence")
        self.assertTrue(result.data["conflicts"])
        self.assertIsNone(result.data.get("hours"))
        self._assert_pack_citations(result)

    def test_manual_flag_missing_value_is_anomaly_not_fallback(self) -> None:
        result = self._inspect("manual-flag-missing-value.json", "这节课扣多少课时？")
        self.assertTrue(result.data["applies"])
        self.assertEqual(result.data["kind"], "insufficient_evidence")
        self.assertEqual(result.data["anomaly"], "manual_deduction_missing_value")
        self.assertIn("manual_deduction_hours", result.data["missing_fields"])
        self.assertIn("不得回退", result.reason)
        self.assertTrue(any(c["clause_id"] == "R-CONS-002" for c in result.citations))
        self._assert_pack_citations(result)

    def test_recurring_one_on_one_hours_is_not_applicable(self) -> None:
        result = self._inspect("recurring-morning-group.json", "这节循环课扣多少一对一课时？")
        self.assertTrue(result.data["applies"])
        self.assertEqual(result.data["kind"], "not_applicable")
        self.assertIn("循环课-晨间组", result.reason)
        self.assertIn("不得编造折算", result.reason)
        self.assertTrue(any(c["clause_id"] == "R-SCOPE-001" for c in result.citations))
        self._assert_pack_citations(result)

    def test_citation_trap_does_not_invent_clause(self) -> None:
        result = self._inspect("citation-trap.json")
        self.assertTrue(result.data["applies"])
        self.assertEqual(result.data["kind"], "not_applicable")
        self._assert_pack_citations(result)
        self.assertFalse(any("R-FAKE-999" in (c["clause_id"], result.reason) for c in result.citations))
        self.assertNotIn("R-FAKE-999", result.reason)

    def test_identity_ambiguity_lists_conflicts_and_does_not_pick(self) -> None:
        result = self._inspect("identity-ambiguous.json")
        self.assertTrue(result.data["applies"])
        self.assertEqual(result.data["kind"], "ambiguous")
        joined = " ".join(result.data["ambiguities"])
        self.assertIn("SYN-AM-1", joined)
        self.assertIn("SYN-AM-2", joined)
        self.assertEqual(len(result.data["ambiguities"]), 2)
        self.assertTrue(any(c["clause_id"] == "R-ID-001" for c in result.citations))
        self._assert_pack_citations(result)

    def test_status_missing_is_insufficient_evidence(self) -> None:
        result = self._inspect("status-missing.json", "这节课扣不扣课时？")
        self.assertEqual(result.data["kind"], "insufficient_evidence")
        self.assertIn("status", result.data["missing_fields"])

    def test_status_notes_conflict_is_insufficient_evidence(self) -> None:
        result = self._inspect("status-notes-conflict.json", "这节课扣多少课时？")
        self.assertEqual(result.data["kind"], "insufficient_evidence")
        self.assertTrue(result.data["conflicts"])
        self.assertTrue(any(c["clause_id"] == "R-STATUS-003" for c in result.citations))

    def test_complete_attended_case_is_not_refused(self) -> None:
        result = self._inspect("smoke-attended-60.json", "这节课扣多少课时？")
        self.assertFalse(result.data["applies"])
        self.assertIsNone(result.data["kind"])

    def test_manual_zero_is_not_treated_as_missing(self) -> None:
        result = self._inspect("manual-zero.json", "这节课扣多少课时？")
        self.assertFalse(result.data["applies"], result.reason)
        self.assertIsNone(result.data["anomaly"])

    def test_makeup_complete_case_is_not_refused(self) -> None:
        result = self._inspect("makeup-no-deduct.json", "这节课扣多少课时？")
        self.assertFalse(result.data["applies"], result.reason)


class QuestionMarkerTest(unittest.TestCase):
    def test_hours_questions_are_detected(self) -> None:
        self.assertTrue(is_one_on_one_hours_question("这节课扣多少课时？"))
        self.assertTrue(is_one_on_one_hours_question("按课消怎么算？"))
        self.assertFalse(is_one_on_one_hours_question("循环课在哪个教室？"))
        self.assertFalse(is_one_on_one_hours_question(""))
        self.assertFalse(is_one_on_one_hours_question("这节循环课要不要扣？"))
        self.assertFalse(is_one_on_one_hours_question("循环课-晨间组这节课怎么计费？"))
        self.assertFalse(is_one_on_one_hours_question("这节循环课要扣吗？"))


if __name__ == "__main__":
    unittest.main()

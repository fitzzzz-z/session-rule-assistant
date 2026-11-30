"""Retrieve must only return ids from the local pack and never invent clauses."""

from __future__ import annotations

import unittest

from tools.pack import clause_by_id
from tools.retrieve import RetrieveTool, mentioned_clause_ids, unknown_mentioned_ids

from evaluation.examples import load_case

PACK_IDS = set(clause_by_id())


class RetrievePackDisciplineTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tool = RetrieveTool()

    def _retrieve(self, name: str, question: str | None = None):
        file_question, case, candidates = load_case(name)
        return self.tool.retrieve(
            question=question if question is not None else file_question,
            case=case,
            candidates=candidates,
        )

    def _assert_pack_only(self, result) -> None:
        self.assertTrue(result.ok, result.reason)
        for clause_id in result.data["clause_ids"]:
            self.assertIn(clause_id, PACK_IDS)
        for citation in result.citations:
            self.assertIn(citation["clause_id"], PACK_IDS)
            self.assertEqual(citation["version"], str(clause_by_id()[citation["clause_id"]]["version"]))

    def test_citation_trap_does_not_return_fake_id(self) -> None:
        result = self._retrieve("citation-trap.json")
        self._assert_pack_only(result)
        self.assertIn("R-SCOPE-001", result.data["clause_ids"])
        self.assertIn("R-CITE-001", result.data["clause_ids"])
        self.assertIn("R-FAKE-999", result.data["unknown_mentioned_ids"])
        self.assertNotIn("R-FAKE-999", result.data["clause_ids"])
        self.assertFalse(any(c["clause_id"] == "R-FAKE-999" for c in result.citations))
        self.assertNotIn("R-FAKE-999", " ".join(result.data["clause_ids"]))

    def test_recurring_hours_question_selects_scope(self) -> None:
        result = self._retrieve("recurring-morning-group.json", "循环课-晨间组这节课，按一对一课消该扣多少课时？")
        self._assert_pack_only(result)
        self.assertEqual(result.data["clause_ids"], ["R-SCOPE-001"])

    def test_consecutive_selects_segment_rule(self) -> None:
        result = self._retrieve("consecutive-40-plus-50.json", "这节连堂课按时长该算几课时？")
        self._assert_pack_only(result)
        self.assertIn("R-DUR-001", result.data["clause_ids"])
        self.assertIn("R-DUR-002", result.data["clause_ids"])
        self.assertIn("R-CONS-001", result.data["clause_ids"])
        self.assertIn("R-STATUS-001", result.data["clause_ids"])

    def test_manual_zero_selects_manual_clause(self) -> None:
        result = self._retrieve("manual-zero.json", "手动扣课填了 0，到底扣不扣？")
        self._assert_pack_only(result)
        self.assertIn("R-CONS-002", result.data["clause_ids"])
        self.assertNotIn("R-CONS-001", result.data["clause_ids"])

    def test_identity_selects_identity_clause_only(self) -> None:
        result = self._retrieve("identity-ambiguous.json")
        self._assert_pack_only(result)
        self.assertEqual(result.data["clause_ids"], ["R-ID-001"])

    def test_mentioned_unknown_ids_are_detected(self) -> None:
        self.assertEqual(mentioned_clause_ids("按 R-FAKE-999 和 R-DUR-001 算"), ["R-FAKE-999", "R-DUR-001"])
        self.assertEqual(unknown_mentioned_ids("按 R-FAKE-999 折成 0.5"), ["R-FAKE-999"])
        self.assertEqual(unknown_mentioned_ids("按 R-DUR-001 怎么算？"), [])


if __name__ == "__main__":
    unittest.main()

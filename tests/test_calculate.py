"""Hard-rule tests for tools.calculate. Synthetic fixtures only."""

from __future__ import annotations

import unittest

from tools.calculate import CalculateTool, hours_for_minutes

from evaluation.examples import load_case


class HoursForMinutesTest(unittest.TestCase):
    def test_boundaries_are_different_bins(self) -> None:
        self.assertEqual(hours_for_minutes(44), 0.5)
        self.assertEqual(hours_for_minutes(45), 1.0)
        self.assertNotEqual(hours_for_minutes(44), hours_for_minutes(45))
        self.assertEqual(hours_for_minutes(89), 1.0)
        self.assertEqual(hours_for_minutes(90), 2.0)
        self.assertNotEqual(hours_for_minutes(89), hours_for_minutes(90))

    def test_upper_band_has_no_third_tier(self) -> None:
        self.assertEqual(hours_for_minutes(120), 2.0)

    def test_non_positive_rejected(self) -> None:
        with self.assertRaises(ValueError):
            hours_for_minutes(0)
        with self.assertRaises(ValueError):
            hours_for_minutes(-1)


class DurationFixturesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tool = CalculateTool()

    def _duration(self, name: str):
        _, case, _ = load_case(name)
        return self.tool.calculate_duration_hours(
            case.get("segments"),
            date=case.get("date"),
            timezone=case.get("timezone"),
        )

    def test_boundary_44_is_half_hour(self) -> None:
        result = self._duration("boundary-44.json")
        self.assertTrue(result.ok)
        self.assertEqual(result.data["duration_hours"], 0.5)
        self.assertEqual(result.data["per_segment"][0]["minutes"], 44)
        self.assertTrue(any(c["clause_id"] == "R-DUR-001" for c in result.citations))

    def test_boundary_45_is_one_hour(self) -> None:
        result = self._duration("boundary-45.json")
        self.assertTrue(result.ok)
        self.assertEqual(result.data["duration_hours"], 1.0)
        self.assertEqual(result.data["per_segment"][0]["minutes"], 45)

    def test_44_and_45_are_different_bins(self) -> None:
        forty_four = self._duration("boundary-44.json")
        forty_five = self._duration("boundary-45.json")
        self.assertNotEqual(forty_four.data["duration_hours"], forty_five.data["duration_hours"])

    def test_boundary_89_is_one_hour(self) -> None:
        result = self._duration("boundary-89.json")
        self.assertTrue(result.ok)
        self.assertEqual(result.data["duration_hours"], 1.0)
        self.assertEqual(result.data["per_segment"][0]["minutes"], 89)

    def test_boundary_90_is_two_hours(self) -> None:
        result = self._duration("boundary-90.json")
        self.assertTrue(result.ok)
        self.assertEqual(result.data["duration_hours"], 2.0)
        self.assertEqual(result.data["per_segment"][0]["minutes"], 90)

    def test_89_and_90_are_different_bins(self) -> None:
        eighty_nine = self._duration("boundary-89.json")
        ninety = self._duration("boundary-90.json")
        self.assertNotEqual(eighty_nine.data["duration_hours"], ninety.data["duration_hours"])

    def test_consecutive_45_plus_45_sum_of_bins(self) -> None:
        result = self._duration("consecutive-45-plus-45.json")
        self.assertTrue(result.ok)
        self.assertEqual(result.data["per_segment"][0]["hours"], 1.0)
        self.assertEqual(result.data["per_segment"][1]["hours"], 1.0)
        self.assertEqual(result.data["duration_hours"], 2.0)
        self.assertTrue(any(c["clause_id"] == "R-DUR-002" for c in result.citations))

    def test_consecutive_40_plus_50_not_merged_then_banded(self) -> None:
        """Merged 90 minutes would be 2; per-segment 0.5 + 1 = 1.5."""
        result = self._duration("consecutive-40-plus-50.json")
        self.assertTrue(result.ok)
        self.assertEqual(result.data["per_segment"][0]["minutes"], 40)
        self.assertEqual(result.data["per_segment"][0]["hours"], 0.5)
        self.assertEqual(result.data["per_segment"][1]["minutes"], 50)
        self.assertEqual(result.data["per_segment"][1]["hours"], 1.0)
        self.assertEqual(result.data["duration_hours"], 1.5)
        self.assertNotEqual(result.data["duration_hours"], 2.0)

    def test_missing_end_does_not_invent_hours(self) -> None:
        result = self._duration("missing-end.json")
        self.assertFalse(result.ok)
        self.assertIsNone(result.data["duration_hours"])
        self.assertIn("segments[0].end", result.data["missing_fields"])

    def test_zero_duration_does_not_invent_hours(self) -> None:
        result = self._duration("zero-duration.json")
        self.assertFalse(result.ok)
        self.assertIsNone(result.data["duration_hours"])
        self.assertTrue(result.data["conflicts"])

    def test_missing_start_does_not_invent_hours(self) -> None:
        result = self._duration("missing-fields.json")
        self.assertFalse(result.ok)
        self.assertIsNone(result.data["duration_hours"])
        self.assertIn("segments[0].start", result.data["missing_fields"])


class ConsumptionAndStatusTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tool = CalculateTool()

    def _evaluate(self, name: str):
        _, case, _ = load_case(name)
        return self.tool.evaluate(case)

    def test_makeup_is_not_deducted(self) -> None:
        result = self._evaluate("makeup-no-deduct.json")
        self.assertTrue(result.ok, result.reason)
        self.assertFalse(result.data["should_deduct"])
        self.assertEqual(result.data["hours"], 0)
        self.assertEqual(result.data["duration_hours"], 1.0)
        self.assertTrue(any(c["clause_id"] == "R-STATUS-002" for c in result.citations))

    def test_manual_zero_is_legal_and_not_treated_as_missing(self) -> None:
        result = self._evaluate("manual-zero.json")
        self.assertTrue(result.ok, result.reason)
        self.assertEqual(result.data["priority_hours"], 0)
        self.assertEqual(result.data["priority_source"], "manual")
        self.assertTrue(result.data["should_deduct"])
        self.assertEqual(result.data["hours"], 0)
        self.assertEqual(result.data["duration_hours"], 1.0)
        self.assertIsNone(result.data["anomaly"])
        self.assertTrue(any(c["clause_id"] == "R-CONS-002" for c in result.citations))

    def test_planned_hours_win_over_duration(self) -> None:
        result = self._evaluate("planned-vs-duration.json")
        self.assertTrue(result.ok, result.reason)
        self.assertEqual(result.data["duration_hours"], 2.0)
        self.assertEqual(result.data["priority_hours"], 1.0)
        self.assertEqual(result.data["priority_source"], "planned")
        self.assertTrue(result.data["should_deduct"])
        self.assertEqual(result.data["hours"], 1.0)

    def test_manual_flag_missing_value_does_not_fall_back(self) -> None:
        result = self._evaluate("manual-flag-missing-value.json")
        self.assertFalse(result.ok)
        self.assertEqual(result.data["anomaly"], "manual_deduction_missing_value")
        self.assertIsNone(result.data["priority_hours"])
        self.assertIsNone(result.data["hours"])
        self.assertIn("manual_deduction_hours", result.data["missing_fields"])

    def test_status_deduct_and_no_deduct_sets(self) -> None:
        _, base, _ = load_case("smoke-attended-60.json")
        for status in ("已到课", "迟到", "缺勤"):
            case = dict(base)
            case["status"] = status
            result = self.tool.evaluate(case)
            self.assertTrue(result.ok, result.reason)
            self.assertTrue(result.data["should_deduct"], status)
            self.assertEqual(result.data["hours"], 1.0, status)
        for status in ("待上", "请假", "已取消", "补课"):
            case = dict(base)
            case["status"] = status
            result = self.tool.evaluate(case)
            self.assertTrue(result.ok, result.reason)
            self.assertFalse(result.data["should_deduct"], status)
            self.assertEqual(result.data["hours"], 0, status)

    def test_citations_come_from_the_pack_only(self) -> None:
        from tools.pack import clause_by_id

        known = set(clause_by_id())
        result = self._evaluate("smoke-attended-60.json")
        self.assertTrue(result.ok)
        for citation in result.citations:
            self.assertIn(citation["clause_id"], known)
            self.assertEqual(citation["version"], str(clause_by_id()[citation["clause_id"]]["version"]))


if __name__ == "__main__":
    unittest.main()

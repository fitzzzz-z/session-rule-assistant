"""Wire-up tests for the evaluation summary, fixture catalog, and web API."""

from __future__ import annotations

import json
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from api.server import Handler
from evaluation.fixtures import list_fixtures, load_fixture
from evaluation.score import RESULTS_PATH, write_scores
from evaluation.summary import load_eval_summary, rescore_and_save
from tests.support import isolate_llm_env

ROOT = Path(__file__).resolve().parents[1]
BASELINE_DIR = ROOT / "eval" / "baseline"
CASES_PATH = BASELINE_DIR / "cases.json"
WEB = ROOT / "web"


def _snapshot(directory: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in directory.iterdir() if path.is_file()}


def setUpModule() -> None:
    isolate_llm_env()


class EvalSummaryTest(unittest.TestCase):
    def test_summary_lists_eighteen_frozen_cases_with_expect(self) -> None:
        with TemporaryDirectory() as tmp:
            summary = load_eval_summary(scores_path=Path(tmp) / "missing.json")
        self.assertEqual(summary["engine_status"], "not_scored")
        self.assertIsNone(summary["passed"])
        self.assertEqual(summary["case_count"], 18)
        rows = [row for group in summary["groups"] for row in group["results"]]
        ids = [row["id"] for row in rows]
        self.assertEqual(len(ids), 18)
        self.assertEqual(len(set(ids)), 18)
        deduct = next(row for row in rows if row["id"] == "U-BND-44")
        self.assertEqual(deduct["expect"]["verdict_kind"], "deduct")
        self.assertIn("课时", deduct["question"] or deduct["title"])
        self.assertEqual(deduct["adjudicate_href"], "/?case=U-BND-44")
        self.assertIsNone(deduct["actual"])
        self.assertIsNone(deduct["passed"])
        # Backward compatible catalog field is still present.
        self.assertTrue(any(group["placeholder_cases"] for group in summary["groups"]))

    def test_rescore_writes_candidate_results_not_baseline(self) -> None:
        before = _snapshot(BASELINE_DIR)
        cases_before = CASES_PATH.read_bytes()
        with TemporaryDirectory() as tmp:
            destination = Path(tmp) / "e2e-scores.json"
            summary = rescore_and_save(scores_path=destination)
            self.assertEqual(summary["engine_status"], "scored")
            self.assertEqual(summary["passed"], 18)
            self.assertEqual(summary["failed"], 0)
            self.assertEqual(summary["failed_ids"], [])
            self.assertTrue(destination.is_file())
            saved = json.loads(destination.read_text(encoding="utf-8"))
            self.assertEqual(saved["passed"], 18)
            self.assertIn("scored_at", saved)
            self.assertTrue(saved["scored_at"].endswith("+08:00") or "+08:00" in saved["scored_at"])
        after = _snapshot(BASELINE_DIR)
        self.assertEqual(before, after)
        self.assertEqual(CASES_PATH.read_bytes(), cases_before)
        self.assertFalse((BASELINE_DIR / "e2e-scores.json").exists())
        self.assertFalse((BASELINE_DIR / "scores.json").exists())

        deduct = next(row for g in summary["groups"] for row in g["results"] if row["id"] == "U-BND-44")
        refuse = next(row for g in summary["groups"] for row in g["results"] if row["id"] == "U-PRI-MANUAL-MISSING")
        self.assertTrue(deduct["passed"])
        self.assertEqual(deduct["actual"]["kind"], "deduct")
        self.assertIn("refuse", deduct["actual"]["tools_called"])
        self.assertIn("retrieve", deduct["actual"]["tools_called"])
        self.assertIn("calculate", deduct["actual"]["tools_called"])
        self.assertTrue(refuse["passed"])
        self.assertEqual(refuse["actual"]["kind"], "insufficient_evidence")
        self.assertEqual(refuse["actual"]["anomaly"], "manual_deduction_missing_value")
        self.assertNotIn("calculate", refuse["actual"]["tools_called"])

    def test_write_scores_rejects_baseline_directory_via_rescore_guard(self) -> None:
        with self.assertRaises(ValueError):
            rescore_and_save(scores_path=BASELINE_DIR / "scores.json")
        self.assertFalse((BASELINE_DIR / "scores.json").exists())


class FixtureCatalogTest(unittest.TestCase):
    def test_list_includes_frozen_and_extra_examples(self) -> None:
        catalog = list_fixtures()
        ids = [item["id"] for item in catalog["baseline_cases"]]
        self.assertEqual(len(ids), 18)
        self.assertIn("U-BND-44", ids)
        self.assertIn("U-REC-001", ids)
        extras = [item["file"] for item in catalog["extra_examples"]]
        self.assertIn("consecutive-45-plus-45.json", extras)
        intent_ids = [item["id"] for item in catalog["intent_candidates"]]
        self.assertIn("C-INT-DEDUCT-OR-NOT", intent_ids)
        self.assertIn("C-INT-HOW-BILLED", intent_ids)

    def test_load_deduct_and_refuse_cases(self) -> None:
        deduct = load_fixture(case_id="U-BND-44")
        self.assertEqual(deduct["id"], "U-BND-44")
        self.assertIn("19:44", deduct["question"])
        self.assertEqual(deduct["case"]["subject_ref"], "学员-A")
        self.assertEqual(deduct["case"]["segments"][0]["end"], "19:44")
        self.assertIsNone(deduct["candidates"])

        missing = load_fixture(case_id="U-PRI-MANUAL-MISSING")
        self.assertTrue(missing["case"]["use_manual_deduction"])
        self.assertIsNone(missing["case"]["manual_deduction_hours"])

        recurring = load_fixture(case_id="U-REC-001")
        self.assertTrue(recurring["case"]["is_recurring_group"])
        self.assertEqual(recurring["case"]["recurring_class_label"], "循环课-晨间组")

        paraphrase = load_fixture(case_id="C-INT-DEDUCT-OR-NOT")
        self.assertEqual(paraphrase["question"], "这节循环课要不要扣？")
        self.assertEqual(paraphrase["source"], "intent_candidate")
        self.assertTrue(paraphrase["case"]["is_recurring_group"])

        ambiguous = load_fixture(case_id="U-ID-AMBIG")
        self.assertEqual(len(ambiguous["candidates"] or []), 2)

    def test_file_lookup_and_path_traversal_rejected(self) -> None:
        loaded = load_fixture(file="boundary-44.json")
        self.assertEqual(loaded["file"], "boundary-44.json")
        self.assertEqual(loaded["case"]["session_id"], "SYN-044")
        with self.assertRaises(ValueError):
            load_fixture(file="../../eval/baseline/cases.json")
        with self.assertRaises(ValueError):
            load_fixture(file="../sessions.json")
        with self.assertRaises(FileNotFoundError):
            load_fixture(file="does-not-exist.json")
        with self.assertRaises(FileNotFoundError):
            load_fixture(case_id="U-DOES-NOT-EXIST")
        with self.assertRaises(ValueError):
            load_fixture()


class WebPagesTest(unittest.TestCase):
    def test_eval_page_is_no_longer_placeholder(self) -> None:
        html = (WEB / "eval.html").read_text(encoding="utf-8")
        script = (WEB / "eval.js").read_text(encoding="utf-8")
        self.assertNotIn("placeholder_cases", html)
        self.assertNotIn("尚未占位", html)
        self.assertIn("/api/eval/summary", script)
        self.assertIn("/api/eval/score", script)
        self.assertIn("/api/eval/score-intent", script)
        self.assertIn("/api/status", script)
        self.assertIn("adjudicate_href", script)
        self.assertIn("失败原因", script)
        html_eval = (WEB / "eval.html").read_text(encoding="utf-8")
        self.assertIn("循环课问句候选集", html_eval)
        self.assertIn("routing-status", html_eval)

    def test_main_page_expands_trace_and_anomaly(self) -> None:
        html = (WEB / "index.html").read_text(encoding="utf-8")
        script = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn("规则裁决台", html)
        self.assertIn("不是排课或签到台账", html)
        self.assertIn("routing-status", html)
        self.assertIn("本次启用 LLM 路由", html)
        self.assertIn("anomaly", script)
        self.assertIn("tools_called", script)
        self.assertIn("clauses_used", script)
        self.assertIn("trace.routing", script)
        self.assertIn("/api/adjudicate", script)
        self.assertIn("/api/status", script)
        self.assertIn('params.get("case")', script)


class HttpApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def _request(self, method: str, path: str, body: bytes | None = None) -> tuple[int, dict]:
        conn = HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            headers = {"Accept": "application/json"}
            if body is not None:
                headers["Content-Type"] = "application/json"
            conn.request(method, path, body=body, headers=headers)
            response = conn.getresponse()
            raw = response.read()
            payload = json.loads(raw.decode("utf-8"))
            return response.status, payload
        finally:
            conn.close()

    def test_eval_summary_and_fixtures_routes(self) -> None:
        status, summary = self._request("GET", "/api/eval/summary")
        self.assertEqual(status, 200)
        self.assertIn(summary["engine_status"], {"scored", "not_scored"})
        self.assertEqual(summary["case_count"], 18)
        self.assertIn("baseline_policy", summary)

        status, catalog = self._request("GET", "/api/fixtures")
        self.assertEqual(status, 200)
        self.assertEqual(len(catalog["baseline_cases"]), 18)

        status, deduct = self._request("GET", "/api/fixture?id=U-BND-44")
        self.assertEqual(status, 200)
        self.assertEqual(deduct["id"], "U-BND-44")
        self.assertEqual(deduct["case"]["segments"][0]["end"], "19:44")

        status, error = self._request("GET", "/api/fixture?file=../../eval/baseline/cases.json")
        self.assertEqual(status, 400)
        self.assertIn("error", error)

        status, missing = self._request("GET", "/api/fixture?id=U-NOT-REAL")
        self.assertEqual(status, 404)

        status, contract = self._request("GET", "/api/contract")
        self.assertEqual(status, 200)
        self.assertEqual(contract["endpoints"]["adjudicate"]["path"], "/api/adjudicate")
        self.assertEqual(contract["endpoints"]["eval_summary"]["path"], "/api/eval/summary")
        self.assertEqual(contract["endpoints"]["eval_score"]["path"], "/api/eval/score")
        self.assertEqual(contract["endpoints"]["status"]["path"], "/api/status")
        self.assertEqual(contract["endpoints"]["eval_intent"]["path"], "/api/eval/intent")
        self.assertEqual(contract["endpoints"]["eval_score_intent"]["path"], "/api/eval/score-intent")
        self.assertIn("routing", contract["endpoints"]["adjudicate"]["response"]["trace"])
        self.assertIn("llm_routing", contract["endpoints"]["adjudicate"]["request"]["meta"])

        status, status_body = self._request("GET", "/api/status")
        self.assertEqual(status, 200)
        self.assertIn("llm_routing", status_body)
        self.assertIn("has_api_key", status_body["llm_routing"])
        self.assertNotIn("api_key", status_body["llm_routing"])
        self.assertFalse(status_body["llm_routing"]["has_api_key"])

        status, intent = self._request("GET", "/api/eval/intent")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(intent["case_count"], 6)
        ids = [row["id"] for row in intent["results"]]
        self.assertIn("C-INT-DEDUCT-OR-NOT", ids)
        self.assertIn("C-INT-HOW-BILLED", ids)

    def test_adjudicate_still_returns_trace(self) -> None:
        fixture = load_fixture(case_id="U-BND-44")
        payload = json.dumps(
            {
                "question": fixture["question"],
                "case": fixture["case"],
                "meta": {"client": "web"},
            },
            ensure_ascii=False,
        ).encode("utf-8")
        status, body = self._request("POST", "/api/adjudicate", payload)
        self.assertEqual(status, 200)
        self.assertEqual(body["verdict"]["kind"], "deduct")
        tools = [entry["tool"] for entry in body["trace"]["tools_called"]]
        self.assertEqual(tools[:2], ["refuse", "retrieve"])
        self.assertIn("calculate", tools)
        self.assertIn("anomaly", body["trace"])

        refuse = load_fixture(case_id="U-PRI-MANUAL-MISSING")
        payload = json.dumps(
            {
                "question": refuse["question"],
                "case": refuse["case"],
                "meta": {"client": "web"},
            },
            ensure_ascii=False,
        ).encode("utf-8")
        status, body = self._request("POST", "/api/adjudicate", payload)
        self.assertEqual(status, 200)
        self.assertEqual(body["verdict"]["kind"], "insufficient_evidence")
        self.assertEqual(body["trace"]["anomaly"], "manual_deduction_missing_value")
        tools = [entry["tool"] for entry in body["trace"]["tools_called"]]
        self.assertIn("refuse", tools)
        self.assertIn("retrieve", tools)
        self.assertNotIn("calculate", tools)

    def test_post_eval_score_writes_candidate_file(self) -> None:
        before = _snapshot(BASELINE_DIR)
        status, summary = self._request("POST", "/api/eval/score")
        self.assertEqual(status, 200)
        self.assertEqual(summary["engine_status"], "scored")
        self.assertEqual(summary["passed"], 18)
        self.assertTrue(RESULTS_PATH.is_file())
        self.assertEqual(_snapshot(BASELINE_DIR), before)
        saved = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(saved["passed"], 18)
        self.assertEqual(saved["case_count"], 18)

    def test_post_score_intent_mock_does_not_write_baseline(self) -> None:
        before = _snapshot(BASELINE_DIR)
        payload = json.dumps({"mode": "mock-llm"}, ensure_ascii=False).encode("utf-8")
        status, body = self._request("POST", "/api/eval/score-intent", payload)
        self.assertEqual(status, 200)
        self.assertEqual(body["engine_status"], "scored")
        self.assertEqual(body["mode"], "mock-llm")
        self.assertEqual(body["passed"], body["case_count"])
        self.assertEqual(body["failed"], 0)
        self.assertEqual(_snapshot(BASELINE_DIR), before)
        self.assertFalse((BASELINE_DIR / "intent-scores.json").exists())


# write_scores is imported so a typo in evaluation.score is caught at import time.
_ = write_scores


if __name__ == "__main__":
    unittest.main()

"""Intent routing is a replaceable layer, not a new adjudicator."""

from __future__ import annotations

import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from api.handler import adjudicate
from evaluation.intent_score import (
    mock_complete_chat,
    score_intent_cases,
    write_intent_scores,
)
from evaluation.score import score_baseline
from orchestrator.llm import (
    INTENT_PROMPT_EXAMPLES,
    SYSTEM_PROMPT,
    LlmRoutingError,
    call_chat_completion,
    parse_intent_response,
)
from orchestrator.routing import ENV_API_KEY, ENV_ROUTING, load_dotenv, resolve_intent
from evaluation.examples import load_case
from tests.support import isolate_llm_env

ROOT = Path(__file__).resolve().parents[1]


def setUpModule() -> None:
    isolate_llm_env()


def _run(
    name: str,
    question: str,
    *,
    llm_routing: bool = False,
    complete_chat=None,
    extra_meta: dict | None = None,
) -> dict:
    file_question, case, candidates = load_case(name)
    del file_question
    meta = {"client": "test", "llm_routing": llm_routing}
    if extra_meta:
        meta.update(extra_meta)
    return adjudicate(
        {
            "question": question,
            "case": case,
            "candidates": candidates,
            "meta": meta,
        },
        complete_chat=complete_chat,
    )


class EnvIsolationTest(unittest.TestCase):
    def setUp(self) -> None:
        isolate_llm_env()
        self.addCleanup(isolate_llm_env)

    def test_no_key_uses_keyword_path(self) -> None:
        result = _run(
            "recurring-morning-group.json",
            "这节循环课要不要扣？",
        )
        self.assertEqual(result["verdict"]["kind"], "insufficient_evidence")
        routing = result["trace"]["routing"]
        self.assertFalse(routing["enabled"])
        self.assertEqual(routing["source"], "keyword")
        self.assertFalse(routing["asks_one_on_one_hours"])
        self.assertFalse(routing["affected_decision"])

    def test_switch_on_without_key_falls_back(self) -> None:
        result = _run(
            "recurring-morning-group.json",
            "这节循环课要不要扣？",
            llm_routing=True,
        )
        self.assertEqual(result["verdict"]["kind"], "insufficient_evidence")
        routing = result["trace"]["routing"]
        self.assertTrue(routing["enabled"])
        self.assertEqual(routing["source"], "fallback")
        self.assertIn("SESSION_RULE_LLM_API_KEY", routing["fallback_reason"] or "")
        self.assertFalse(routing["asks_one_on_one_hours"])


class MockRoutingTest(unittest.TestCase):
    def setUp(self) -> None:
        isolate_llm_env()
        self.addCleanup(isolate_llm_env)

    def test_keyword_misses_paraphrases_but_mock_llm_hits(self) -> None:
        question = "这节循环课要不要扣？"
        keyword = _run("recurring-morning-group.json", question)
        self.assertEqual(keyword["verdict"]["kind"], "insufficient_evidence")
        self.assertIn("planned_hours", keyword["trace"]["missing_fields"])

        routed = _run(
            "recurring-morning-group.json",
            question,
            llm_routing=True,
            complete_chat=mock_complete_chat,
        )
        self.assertEqual(routed["verdict"]["kind"], "not_applicable")
        self.assertIsNone(routed["verdict"]["hours"])
        self.assertIsNone(routed["verdict"]["duration_hours"])
        self.assertTrue(any(c["clause_id"] == "R-SCOPE-001" for c in routed["citations"]))
        routing = routed["trace"]["routing"]
        self.assertEqual(routing["source"], "llm")
        self.assertTrue(routing["asks_one_on_one_hours"])
        self.assertFalse(routing["keyword_asks_one_on_one_hours"])
        self.assertTrue(routing["affected_decision"])
        self.assertIn("关键词未命中", routing["summary"])

    def test_billing_paraphrase_is_not_applicable_with_mock(self) -> None:
        result = _run(
            "recurring-morning-group.json",
            "循环课-晨间组这节课怎么计费？",
            llm_routing=True,
            complete_chat=mock_complete_chat,
        )
        self.assertEqual(result["verdict"]["kind"], "not_applicable")
        self.assertTrue(result["trace"]["routing"]["affected_decision"])

    def test_llm_failure_falls_back_and_is_recorded(self) -> None:
        def boom(messages, config):
            raise LlmRoutingError("模拟超时")

        result = _run(
            "recurring-morning-group.json",
            "这节循环课要不要扣？",
            llm_routing=True,
            complete_chat=boom,
        )
        self.assertEqual(result["verdict"]["kind"], "insufficient_evidence")
        routing = result["trace"]["routing"]
        self.assertEqual(routing["source"], "fallback")
        self.assertEqual(routing["fallback_reason"], "模拟超时")
        self.assertFalse(routing["affected_decision"])

    def test_llm_cannot_override_insufficient_evidence(self) -> None:
        def claim_hours(messages, config):
            return json.dumps(
                {
                    "asks_one_on_one_hours": False,
                    "hours": 2,
                    "verdict": "deduct",
                    "clause_id": "R-FAKE-999",
                }
            )

        result = _run(
            "missing-end.json",
            "这节课该扣多少课时？",
            llm_routing=True,
            complete_chat=claim_hours,
        )
        self.assertEqual(result["verdict"]["kind"], "insufficient_evidence")
        self.assertIsNone(result["verdict"]["hours"])
        self.assertIsNone(result["verdict"]["duration_hours"])
        self.assertIn("segments[0].end", result["trace"]["missing_fields"])
        tools = [item["tool"] for item in result["trace"]["tools_called"]]
        self.assertIn("refuse", tools)
        self.assertNotIn("calculate", tools)
        blob = json.dumps(result, ensure_ascii=False)
        self.assertNotIn("R-FAKE-999", blob)

    def test_llm_cannot_fill_manual_deduction_gap(self) -> None:
        def claim_ready(messages, config):
            return json.dumps({"asks_one_on_one_hours": True, "hours": 1, "verdict": "deduct"})

        result = _run(
            "manual-flag-missing-value.json",
            "这节课扣多少课时？",
            llm_routing=True,
            complete_chat=claim_ready,
        )
        self.assertEqual(result["verdict"]["kind"], "insufficient_evidence")
        self.assertIsNone(result["verdict"]["hours"])
        self.assertEqual(result["trace"]["anomaly"], "manual_deduction_missing_value")
        self.assertIn("manual_deduction_hours", result["trace"]["missing_fields"])

    def test_keyword_hit_is_not_undone_by_llm_false(self) -> None:
        def say_false(messages, config):
            return json.dumps({"asks_one_on_one_hours": False, "hours": 0.5})

        result = _run(
            "recurring-morning-group.json",
            "循环课-晨间组这节课，按一对一课消该扣多少课时？",
            llm_routing=True,
            complete_chat=say_false,
        )
        self.assertEqual(result["verdict"]["kind"], "not_applicable")
        routing = result["trace"]["routing"]
        self.assertTrue(routing["asks_one_on_one_hours"])
        self.assertTrue(routing["keyword_asks_one_on_one_hours"])
        self.assertFalse(routing["llm_asks_one_on_one_hours"])
        self.assertFalse(routing["affected_decision"])
        self.assertIn("仍以关键词为准", routing["summary"])

    def test_parse_intent_ignores_verdict_and_requires_boolean(self) -> None:
        self.assertTrue(
            parse_intent_response('{"asks_one_on_one_hours": true, "hours": 2, "verdict": "deduct"}')
        )
        self.assertFalse(parse_intent_response('```json\n{"asks_one_on_one_hours": false}\n```'))
        with self.assertRaises(LlmRoutingError):
            parse_intent_response('{"hours": 1}')
        with self.assertRaises(LlmRoutingError):
            parse_intent_response("not json")

    def test_http_client_is_not_used_when_complete_chat_is_injected(self) -> None:
        with patch("orchestrator.llm.call_chat_completion", side_effect=AssertionError("should not call")):
            result = _run(
                "recurring-morning-group.json",
                "这节循环课怎么计费？",
                llm_routing=True,
                complete_chat=mock_complete_chat,
            )
        self.assertEqual(result["verdict"]["kind"], "not_applicable")

    def test_dotenv_does_not_override_existing_env(self) -> None:
        os.environ[ENV_ROUTING] = "off"
        os.environ["SESSION_RULE_LLM_ALLOW_NETWORK"] = "off"
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            path.write_text(
                "SESSION_RULE_LLM_ROUTING=on\nSESSION_RULE_LLM_API_KEY=secret-should-not-leak\n",
                encoding="utf-8",
            )
            load_dotenv(path)
            self.assertEqual(os.environ[ENV_ROUTING], "off")
            self.assertEqual(os.environ.get(ENV_API_KEY), "secret-should-not-leak")
            decision = resolve_intent("要不要扣？", {"meta": {"llm_routing": True}})
        self.assertNotIn("secret-should-not-leak", json.dumps(decision.to_dict()))
        self.assertEqual(decision.source, "fallback")


class BaselineAndCandidateTest(unittest.TestCase):
    def setUp(self) -> None:
        isolate_llm_env()
        self.addCleanup(isolate_llm_env)

    def test_frozen_baseline_still_passes_with_llm_off(self) -> None:
        report = score_baseline(llm_routing=False)
        self.assertEqual(report["passed"], 18)
        self.assertEqual(report["failed"], 0)

    def test_frozen_baseline_does_not_regress_with_mock_llm(self) -> None:
        report = score_baseline(llm_routing=True, complete_chat=mock_complete_chat)
        failed = [f"{item['id']}: {item['errors']}" for item in report["results"] if not item["passed"]]
        self.assertEqual(failed, [], msg="开启 mock LLM 后冻结基线发生回退")
        self.assertEqual(report["passed"], 18)

    def test_candidate_set_keyword_misses_known_paraphrases(self) -> None:
        report = score_intent_cases(mode="keyword")
        missed = {
            item["id"]
            for item in report["results"]
            if not item["keyword_expected_hit"] and not item["passed"]
        }
        self.assertIn("C-INT-DEDUCT-OR-NOT", missed)
        self.assertIn("C-INT-HOW-BILLED", missed)
        control = next(item for item in report["results"] if item["id"] == "C-INT-CONTROL-KEYWORD")
        self.assertTrue(control["passed"])
        self.assertTrue(control["keyword_hit"])
        self.assertLess(report["passed"], report["case_count"])

    def test_candidate_set_passes_with_mock_llm(self) -> None:
        report = score_intent_cases(mode="mock-llm")
        failed = [f"{item['id']}: {item['errors']}" for item in report["results"] if not item["passed"]]
        self.assertEqual(failed, [])
        self.assertEqual(report["passed"], report["case_count"])
        self.assertGreaterEqual(report["case_count"], 25)
        self.assertLessEqual(report["case_count"], 30)
        hit = next(item for item in report["results"] if item["id"] == "C-INT-DEDUCT-OR-NOT")
        self.assertTrue((hit.get("routing") or {}).get("affected_decision"))
        metrics = report["metrics"]
        self.assertEqual(metrics["accuracy"], 1.0)
        self.assertEqual(metrics["refusal_recall"], 1.0)
        self.assertEqual(metrics["citation_completeness"], 1.0)
        self.assertEqual(metrics["fallback_rate"], 0.0)
        self.assertEqual(metrics["cost_usd"]["total_estimated"], 0.0)
        self.assertIsNotNone(metrics["latency_ms"]["p95"])
        self.assertFalse(metrics["live_model_score"])

    def test_write_intent_scores_rejects_baseline_directory(self) -> None:
        report = score_intent_cases(mode="mock-llm")
        with self.assertRaises(ValueError):
            write_intent_scores(report, path=ROOT / "eval" / "baseline" / "intent-scores.json")
        self.assertFalse((ROOT / "eval" / "baseline" / "intent-scores.json").exists())


class HttpClientSafetyTest(unittest.TestCase):
    def test_error_messages_redact_secrets(self) -> None:
        def opener(request, timeout=None):
            raise RuntimeError(f"Authorization {request.headers.get('Authorization')}")

        with self.assertRaises(LlmRoutingError) as ctx:
            call_chat_completion(
                [{"role": "user", "content": "要不要扣？"}],
                {"api_key": "sk-secret-value", "base_url": "https://example.invalid/v1", "model": "demo"},
                opener=opener,
            )
        self.assertNotIn("sk-secret-value", str(ctx.exception))

    def test_missing_key_does_not_open_network(self) -> None:
        def opener(request, timeout=None):
            raise AssertionError("network should not be used")

        with self.assertRaises(LlmRoutingError):
            call_chat_completion(
                [{"role": "user", "content": "要不要扣？"}],
                {"api_key": "", "base_url": "https://example.invalid/v1", "model": "demo"},
                opener=opener,
            )


V1_LIVE_FALSE_NEGATIVES = (
    "这节循环课要不要扣？",
    "循环课-晨间组这节课怎么计费？",
    "这节循环课该不该扣掉？",
    "这节循环课费用怎么算？",
    "这节循环课要扣吗？",
    "循环课-晨间组这节课怎么收费？",
    "这节循环课怎么给我算钱？",
    "循环课-晨间组这节课课费怎么结？",
    "循环课-晨间组要消几节？",
    "循环课-周末组这节费用怎么算？",
)

SCHEDULE_OR_TEACHER_QUESTIONS = (
    "这节循环课今天几点开始？",
    "下午那节课换哪位老师？",
    "循环课-晨间组在哪个教室上？",
    "老师今天来吗？",
)


class RoutingPromptContractTest(unittest.TestCase):
    def test_prompt_judges_billing_intent_not_course_type(self) -> None:
        prompt = SYSTEM_PROMPT
        for needle in ("扣课", "课消", "计费", "费用折算", "循环课", "R-SCOPE-001", "refuse", "老师", "时间"):
            self.assertIn(needle, prompt)
        self.assertIn("不要因为问句里出现「循环课」或未出现「一对一」就返回 false", prompt)
        self.assertIn("字段名保持 asks_one_on_one_hours", prompt)
        self.assertIn("不是「这节课是不是一对一」", prompt)
        self.assertNotIn("只判断用户问题是否在询问一对一课时", prompt)

    def test_prompt_examples_cover_recurring_billing_and_schedule(self) -> None:
        hits = [item for item in INTENT_PROMPT_EXAMPLES if item["asks_one_on_one_hours"] is True]
        misses = [item for item in INTENT_PROMPT_EXAMPLES if item["asks_one_on_one_hours"] is False]
        self.assertGreaterEqual(len(hits), 2)
        self.assertGreaterEqual(len(misses), 2)
        self.assertTrue(any("循环课" in str(item["question"]) for item in hits))
        self.assertTrue(any("老师" in str(item["question"]) or "几点" in str(item["question"]) for item in misses))
        for item in INTENT_PROMPT_EXAMPLES:
            question = str(item["question"])
            flag = "true" if item["asks_one_on_one_hours"] else "false"
            self.assertIn(question, SYSTEM_PROMPT)
            self.assertIn(f'{{"asks_one_on_one_hours": {flag}}}', SYSTEM_PROMPT)
            self.assertIn(question, SYSTEM_PROMPT)


class MockIntentClassificationTest(unittest.TestCase):
    def test_mock_hits_v1_live_false_negatives(self) -> None:
        for question in V1_LIVE_FALSE_NEGATIVES:
            raw = mock_complete_chat([{"role": "user", "content": question}], {})
            self.assertTrue(
                parse_intent_response(raw),
                msg=f"mock-llm 应打中口语化循环课计费/扣课问法：{question}",
            )

    def test_mock_does_not_hit_schedule_or_teacher_questions(self) -> None:
        for question in SCHEDULE_OR_TEACHER_QUESTIONS:
            raw = mock_complete_chat([{"role": "user", "content": question}], {})
            self.assertFalse(
                parse_intent_response(raw),
                msg=f"mock-llm 不应把纯时间/老师问句判为计费意图：{question}",
            )


if __name__ == "__main__":
    unittest.main()

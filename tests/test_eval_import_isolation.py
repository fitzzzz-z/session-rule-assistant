"""Regression: scoring imports must not wipe SESSION_RULE_LLM_* env vars."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

LLM_ENV = {
    "SESSION_RULE_LLM_ROUTING": "on",
    "SESSION_RULE_LLM_API_KEY": "session-rule-regression-sentinel",
    "SESSION_RULE_LLM_BASE_URL": "https://example.invalid/v1",
    "SESSION_RULE_LLM_MODEL": "unit-test-model",
    "SESSION_RULE_LLM_TIMEOUT": "9",
    "SESSION_RULE_LLM_ALLOW_NETWORK": "on",
}


class EvalImportDoesNotClearLlmEnvTest(unittest.TestCase):
    def test_scoring_imports_preserve_session_rule_llm_env(self) -> None:
        """Fresh interpreter: import evaluation/score_intent without clearing LLM env.

        This must not run in the current process: unittest already imported the
        tests package, whose isolate_llm_env() would otherwise mask the bug.
        """
        env = os.environ.copy()
        env.update(LLM_ENV)
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(ROOT) + (os.pathsep + existing if existing else "")
        script = r"""
import importlib.util
import os
import sys
from pathlib import Path

root = Path(sys.argv[1])
expected = {
    "SESSION_RULE_LLM_ROUTING": "on",
    "SESSION_RULE_LLM_API_KEY": "session-rule-regression-sentinel",
    "SESSION_RULE_LLM_BASE_URL": "https://example.invalid/v1",
    "SESSION_RULE_LLM_MODEL": "unit-test-model",
    "SESSION_RULE_LLM_TIMEOUT": "9",
    "SESSION_RULE_LLM_ALLOW_NETWORK": "on",
}

import evaluation.score
import evaluation.intent_score
import evaluation.fixtures
import evaluation.metrics
import orchestrator.routing

for rel in (
    Path("eval") / "candidate" / "score_intent.py",
    Path("eval") / "candidate" / "check_pending_freeze.py",
):
    name = rel.stem + "_entry"
    spec = importlib.util.spec_from_file_location(name, root / rel)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)

after = {key: os.environ.get(key) for key in expected}
if "tests" in sys.modules:
    raise SystemExit("evaluation/eval import path imported the tests package")
if after != expected:
    raise SystemExit(f"env changed: expected={expected!r} after={after!r}")
print("PRESERVED")
"""
        result = subprocess.run(
            [sys.executable, "-c", script, str(ROOT)],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            result.returncode,
            0,
            msg=f"stdout={result.stdout!r}\nstderr={result.stderr!r}",
        )
        self.assertIn("PRESERVED", result.stdout)


if __name__ == "__main__":
    unittest.main()

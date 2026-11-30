from __future__ import annotations

import os

LLM_ENV_KEYS = (
    "SESSION_RULE_LLM_ROUTING",
    "SESSION_RULE_LLM_API_KEY",
    "SESSION_RULE_LLM_BASE_URL",
    "SESSION_RULE_LLM_MODEL",
    "SESSION_RULE_LLM_TIMEOUT",
    "SESSION_RULE_LLM_ALLOW_NETWORK",
)


def isolate_llm_env() -> None:
    """Drop LLM env vars so default tests never make outbound calls."""
    for key in LLM_ENV_KEYS:
        os.environ.pop(key, None)

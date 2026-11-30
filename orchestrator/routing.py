"""Replaceable question-intent router.

The router only classifies whether the question asks about deduction,
consumption, billing, or fee conversion. It never produces a verdict or hours,
and it does not decide whether a recurring class falls under one-on-one rules;
that scope check stays in the deterministic refuse tool (R-SCOPE-001).
Keyword hard rules remain the default and coexist with optional LLM routing:
when LLM is on and succeeds, the used intent is the union of both, so a
keyword hit cannot be undone. On failure, the path falls back to keywords.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from orchestrator.llm import (
    CompleteChat,
    LlmRoutingError,
    build_messages,
    call_chat_completion,
    parse_intent_response,
)
from tools.refuse import is_one_on_one_hours_question

ROOT = Path(__file__).resolve().parents[1]

ENV_ROUTING = "SESSION_RULE_LLM_ROUTING"
ENV_API_KEY = "SESSION_RULE_LLM_API_KEY"
ENV_BASE_URL = "SESSION_RULE_LLM_BASE_URL"
ENV_MODEL = "SESSION_RULE_LLM_MODEL"
ENV_TIMEOUT = "SESSION_RULE_LLM_TIMEOUT"
ENV_ALLOW_NETWORK = "SESSION_RULE_LLM_ALLOW_NETWORK"

LLM_ENV_KEYS = (
    ENV_ROUTING,
    ENV_API_KEY,
    ENV_BASE_URL,
    ENV_MODEL,
    ENV_TIMEOUT,
    ENV_ALLOW_NETWORK,
)

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_TIMEOUT = 8.0

_TRUE = {"1", "true", "on", "yes", "enable", "enabled"}
_FALSE = {"0", "false", "off", "no", "disable", "disabled"}


def parse_switch(value: Any) -> bool | None:
    """Return True/False for a recognized switch, or None if unset/unrecognized."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text == "":
        return None
    if text in _TRUE:
        return True
    if text in _FALSE:
        return False
    return None


def load_dotenv(path: Path | None = None) -> None:
    """Load KEY=VALUE lines from .env without overriding existing environment variables."""
    env_path = path or (ROOT / ".env")
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key or key in os.environ:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        os.environ[key] = value


def _timeout_from_env() -> float:
    raw = os.environ.get(ENV_TIMEOUT)
    if not raw:
        return DEFAULT_TIMEOUT
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_TIMEOUT
    return value if value > 0 else DEFAULT_TIMEOUT


@dataclass(frozen=True)
class RoutingConfig:
    requested: bool
    has_api_key: bool
    allow_network: bool
    api_key: str | None
    base_url: str
    model: str
    timeout: float

    @property
    def enabled(self) -> bool:
        return self.requested


def load_routing_config(payload: dict[str, Any] | None = None) -> RoutingConfig:
    meta = ((payload or {}).get("meta") or {})
    if not isinstance(meta, dict):
        meta = {}
    request_switch = parse_switch(meta.get("llm_routing"))
    env_switch = parse_switch(os.environ.get(ENV_ROUTING))
    requested = bool(env_switch) if request_switch is None else request_switch
    api_key = os.environ.get(ENV_API_KEY) or ""
    base_url = (os.environ.get(ENV_BASE_URL) or DEFAULT_BASE_URL).strip() or DEFAULT_BASE_URL
    model = (os.environ.get(ENV_MODEL) or DEFAULT_MODEL).strip() or DEFAULT_MODEL
    network_switch = parse_switch(os.environ.get(ENV_ALLOW_NETWORK))
    return RoutingConfig(
        requested=requested,
        has_api_key=bool(api_key),
        allow_network=True if network_switch is None else network_switch,
        api_key=api_key or None,
        base_url=base_url,
        model=model,
        timeout=_timeout_from_env(),
    )


def routing_status(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Public status for the UI. Never includes the API key or a full credential URL."""
    config = load_routing_config(payload)
    custom_base = (os.environ.get(ENV_BASE_URL) or "").strip()
    return {
        "requested": config.requested,
        "has_api_key": config.has_api_key,
        "enabled": config.requested and (config.has_api_key or False),
        "usable": config.requested and config.has_api_key and config.allow_network,
        "model": config.model if config.requested else None,
        "base_url_configured": bool(custom_base),
        "allow_network": config.allow_network,
        "default_path": "keyword",
        "note": "未配置密钥或未打开开关时走关键词硬定性；克隆即可跑，不强制要求密钥。",
    }


@dataclass
class RoutingDecision:
    enabled: bool
    source: str
    asks_one_on_one_hours: bool
    keyword_asks_one_on_one_hours: bool
    llm_asks_one_on_one_hours: bool | None
    affected_decision: bool
    fallback_reason: str | None
    model: str | None
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "source": self.source,
            "asks_one_on_one_hours": self.asks_one_on_one_hours,
            "keyword_asks_one_on_one_hours": self.keyword_asks_one_on_one_hours,
            "llm_asks_one_on_one_hours": self.llm_asks_one_on_one_hours,
            "affected_decision": self.affected_decision,
            "fallback_reason": self.fallback_reason,
            "model": self.model,
            "summary": self.summary,
        }


def _keyword_decision(keyword_hit: bool) -> RoutingDecision:
    return RoutingDecision(
        enabled=False,
        source="keyword",
        asks_one_on_one_hours=keyword_hit,
        keyword_asks_one_on_one_hours=keyword_hit,
        llm_asks_one_on_one_hours=None,
        affected_decision=False,
        fallback_reason=None,
        model=None,
        summary="未启用 LLM 路由，使用关键词硬定性。"
        + ("判定问句在问一对一课消、计费或扣课。" if keyword_hit else "判定问句未命中一对一课消/计费关键词。"),
    )


def _fallback_decision(keyword_hit: bool, reason: str, model: str | None) -> RoutingDecision:
    return RoutingDecision(
        enabled=True,
        source="fallback",
        asks_one_on_one_hours=keyword_hit,
        keyword_asks_one_on_one_hours=keyword_hit,
        llm_asks_one_on_one_hours=None,
        affected_decision=False,
        fallback_reason=reason,
        model=model,
        summary=f"LLM 路由失败，已回退到关键词硬定性：{reason}",
    )


def _impact_summary(
    *,
    keyword_hit: bool,
    llm_hit: bool,
    used: bool,
    model: str | None,
) -> str:
    model_text = f"（{model}）" if model else ""
    if llm_hit and not keyword_hit:
        return (
            f"已启用 LLM 路由{model_text}。关键词未命中，LLM 判定问句在问一对一课消、计费或扣课，"
            "因此按该意图交回编排器。"
        )
    if keyword_hit and not llm_hit:
        return (
            f"已启用 LLM 路由{model_text}。关键词已命中；LLM 未判定为该意图，仍以关键词为准，"
            "避免回退已冻结口径。"
        )
    if used:
        return f"已启用 LLM 路由{model_text}。LLM 与关键词均判定问句在问一对一课消、计费或扣课。"
    return f"已启用 LLM 路由{model_text}。LLM 与关键词均未将问句判定为一对一课消/计费意图。"


def resolve_intent(
    question: str | None,
    payload: dict[str, Any] | None = None,
    *,
    complete_chat: CompleteChat | None = None,
) -> RoutingDecision:
    """Classify question intent. LLM never overrides a keyword hit or emits a verdict."""
    keyword_hit = is_one_on_one_hours_question(question)
    config = load_routing_config(payload)
    if not config.requested:
        return _keyword_decision(keyword_hit)

    if complete_chat is None and not config.has_api_key:
        return _fallback_decision(keyword_hit, "未配置 SESSION_RULE_LLM_API_KEY", config.model)
    if complete_chat is None and not config.allow_network:
        return _fallback_decision(
            keyword_hit,
            "未允许外网调用（需设置 SESSION_RULE_LLM_ALLOW_NETWORK=on）",
            config.model,
        )

    chat = complete_chat or (
        lambda messages, cfg: call_chat_completion(messages, cfg)
    )
    try:
        raw = chat(
            build_messages(question or ""),
            {
                "api_key": config.api_key,
                "base_url": config.base_url,
                "model": config.model,
                "timeout": config.timeout,
            },
        )
        llm_hit = parse_intent_response(raw)
    except LlmRoutingError as exc:
        return _fallback_decision(keyword_hit, str(exc), config.model)
    except Exception:
        return _fallback_decision(keyword_hit, "LLM 路由过程出现未预期错误", config.model)

    used = keyword_hit or llm_hit
    affected = llm_hit and not keyword_hit
    return RoutingDecision(
        enabled=True,
        source="llm",
        asks_one_on_one_hours=used,
        keyword_asks_one_on_one_hours=keyword_hit,
        llm_asks_one_on_one_hours=llm_hit,
        affected_decision=affected,
        fallback_reason=None,
        model=config.model,
        summary=_impact_summary(
            keyword_hit=keyword_hit,
            llm_hit=llm_hit,
            used=used,
            model=config.model,
        ),
    )

"""OpenAI-compatible chat client for intent routing only.

This module must not produce a verdict or hours. It only asks the model
whether a question is about one-on-one hours, consumption, deduction, or billing.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Callable

SYSTEM_PROMPT = """你是课次规则助手的问句意图分类器，不是裁决器。
只判断用户问题是否在询问一对一课时、课消、扣课、计费、收费或折算。
不要计算课时，不要给出是否扣课的结论，不要编造规则条款，不要补全缺失字段。
只输出一个 JSON 对象，且只有一个布尔字段：
{"asks_one_on_one_hours": true} 或 {"asks_one_on_one_hours": false}
不要输出 hours、verdict、条款编号或其他字段的取值说明。"""


class LlmRoutingError(Exception):
    """Safe-to-display routing failure. Must never include secrets."""


CompleteChat = Callable[[list[dict[str, str]], dict[str, Any]], str]


def build_messages(question: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": str(question).strip()},
    ]


def _extract_json_object(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if not raw:
        raise LlmRoutingError("模型返回为空")
    if raw.startswith("```"):
        lines = raw.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        raw = "\n".join(lines).strip()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise LlmRoutingError("模型返回不是 JSON 对象") from None
        try:
            payload = json.loads(raw[start : end + 1])
        except json.JSONDecodeError as exc:
            raise LlmRoutingError("模型返回无法解析为 JSON") from exc
    if not isinstance(payload, dict):
        raise LlmRoutingError("模型返回不是 JSON 对象")
    return payload


def parse_intent_response(text: str) -> bool:
    """Read only asks_one_on_one_hours. Ignore hours, verdict, and any other keys."""
    payload = _extract_json_object(text)
    value = payload.get("asks_one_on_one_hours")
    if isinstance(value, bool):
        return value
    raise LlmRoutingError("asks_one_on_one_hours 缺失或不是布尔值")


def _completions_url(base_url: str) -> str:
    root = (base_url or "https://api.openai.com/v1").strip().rstrip("/")
    if root.endswith("/chat/completions"):
        return root
    return f"{root}/chat/completions"


def _redact(text: str, secret: str | None) -> str:
    if not secret or not text:
        return text
    return text.replace(secret, "[redacted]")


def call_chat_completion(
    messages: list[dict[str, str]],
    config: dict[str, Any],
    *,
    opener: Callable[..., Any] | None = None,
    usage_out: dict[str, Any] | None = None,
) -> str:
    """POST to an OpenAI-compatible /chat/completions endpoint. No secrets in errors.

    If usage_out is provided, it is filled with token counts from the API
    `usage` object when present. Never copies the API key into usage_out.
    """
    api_key = config.get("api_key") or ""
    if not api_key:
        raise LlmRoutingError("未配置 API 密钥")
    timeout = config.get("timeout") or 8
    try:
        timeout_s = float(timeout)
    except (TypeError, ValueError):
        timeout_s = 8.0
    body = json.dumps(
        {
            "model": config.get("model") or "gpt-4o-mini",
            "temperature": 0,
            "messages": messages,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        _completions_url(str(config.get("base_url") or "https://api.openai.com/v1")),
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(request, timeout=timeout_s) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        raise LlmRoutingError(_redact(f"LLM 接口返回 HTTP {exc.code}", api_key)) from None
    except urllib.error.URLError:
        raise LlmRoutingError("无法连接 LLM 接口") from None
    except TimeoutError:
        raise LlmRoutingError("LLM 接口超时") from None
    except Exception:
        raise LlmRoutingError("调用 LLM 接口失败") from None
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LlmRoutingError("LLM 接口返回无法解析") from exc
    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LlmRoutingError("LLM 接口返回缺少 message.content") from exc
    if not isinstance(content, str):
        raise LlmRoutingError("LLM 接口返回的 content 不是文本")
    if usage_out is not None:
        usage_out.clear()
        usage = payload.get("usage") if isinstance(payload, dict) else None
        if isinstance(usage, dict):
            prompt = usage.get("prompt_tokens")
            completion = usage.get("completion_tokens")
            total = usage.get("total_tokens")
            if isinstance(prompt, int):
                usage_out["prompt_tokens"] = prompt
            if isinstance(completion, int):
                usage_out["completion_tokens"] = completion
            if isinstance(total, int):
                usage_out["total_tokens"] = total
            if usage_out:
                usage_out["source"] = "api"
    return content

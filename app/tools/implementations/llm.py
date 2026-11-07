"""Local Qwen LLM implementation for Auto Engine."""

from __future__ import annotations

import json
from typing import Any, Dict
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


LLM_ENDPOINT = "http://127.0.0.1:8080/v1/chat/completions"
DEFAULT_TIMEOUT = 120
DEFAULT_MAX_TOKENS = 512


def execute_llm(
    messages: list[Dict[str, str]],
    *,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    temperature: float = 0.2,
    enable_thinking: bool = True,
    timeout: int = DEFAULT_TIMEOUT,
) -> Dict[str, Any]:
    """Send a controlled inference request to the local Qwen server."""

    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a non-empty list.")

    if max_tokens <= 0:
        raise ValueError("max_tokens must be greater than zero.")

    if timeout <= 0:
        raise ValueError("timeout must be greater than zero.")

    payload = {
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "chat_template_kwargs": {
            "enable_thinking": bool(enable_thinking),
        },
    }

    request = Request(
        LLM_ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except HTTPError as exc:
        try:
            body = exc.read().decode("utf-8", errors="replace")
        finally:
            exc.close()

        return {
            "success": False,
            "status_code": exc.code,
            "error": body or f"HTTP error: {exc.code}",
        }
    except URLError as exc:
        return {
            "success": False,
            "error": f"Local LLM connection error: {exc.reason}",
        }

    try:
        result = json.loads(raw)
    except json.JSONDecodeError as exc:
        return {
            "success": False,
            "error": f"Invalid JSON returned by local LLM: {exc}",
        }

    choices = result.get("choices")

    if not isinstance(choices, list) or not choices:
        return {
            "success": False,
            "error": "Local LLM response did not contain choices.",
        }

    message = choices[0].get("message", {})

    return {
        "success": True,
        "content": message.get("content", ""),
        "reasoning_content": message.get("reasoning_content", ""),
        "finish_reason": choices[0].get("finish_reason"),
        "model": result.get("model"),
        "usage": result.get("usage", {}),
    }


def register_llm_implementation(executor: Any) -> None:
    """Register the local LLM implementation with ToolExecutor."""

    executor.register_implementation(
        "llm",
        execute_llm,
    )

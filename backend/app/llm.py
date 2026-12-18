"""Model profiles and the model gateway used by the native runtime.

The gateway speaks two wire protocols: OpenAI-compatible chat completions
(DeepSeek, OpenAI-compatible endpoints) and Anthropic Messages.  It never
invents token counts: when the provider does not return usage the result is
marked ``unavailable``.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import httpx

from . import config


class LLMError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None, raw: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.raw = raw


@dataclass
class ModelProfile:
    key: str
    label: str
    provider: str
    model: str
    base_url: str
    api_key: str
    available: bool
    unavailable_reason: str = ""
    capabilities: dict[str, Any] = field(default_factory=dict)

    def public(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "provider": self.provider,
            "model": self.model,
            "base_url": self.base_url,
            "configured": bool(self.api_key and self.model),
            "available": self.available,
            "unavailable_reason": self.unavailable_reason,
            "capabilities": self.capabilities,
        }


@dataclass
class LLMResult:
    text: str
    reasoning: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0
    total_tokens: int = 0
    token_source: str = "unavailable"
    model: str = ""
    raw: dict[str, Any] = field(default_factory=dict)
    duration_ms: int = 0


def _model_profiles() -> list[ModelProfile]:
    stub = config.FORCE_STUB
    profiles: list[ModelProfile] = []

    ds_available = bool(config.DEEPSEEK_API_KEY) and not stub
    profiles.append(
        ModelProfile(
            key="deepseek-chat",
            label=f"DeepSeek Flash · {config.DEEPSEEK_CHAT_MODEL}",
            provider="deepseek",
            model=config.DEEPSEEK_CHAT_MODEL,
            base_url=config.DEEPSEEK_BASE_URL,
            api_key=config.DEEPSEEK_API_KEY,
            available=ds_available,
            unavailable_reason="" if ds_available else "DEEPSEEK_API_KEY is not configured",
            capabilities={"json_mode": True, "reasoning": True, "temperature": True},
        )
    )
    profiles.append(
        ModelProfile(
            key="deepseek-reasoner",
            label=f"DeepSeek Pro · {config.DEEPSEEK_REASONER_MODEL}",
            provider="deepseek",
            model=config.DEEPSEEK_REASONER_MODEL,
            base_url=config.DEEPSEEK_BASE_URL,
            api_key=config.DEEPSEEK_API_KEY,
            available=ds_available,
            unavailable_reason="" if ds_available else "DEEPSEEK_API_KEY is not configured",
            capabilities={"json_mode": True, "reasoning": True, "temperature": False},
        )
    )

    for key, label, model_name in (
        ("claude-sonnet", "Claude Sonnet", config.CLAUDE_SONNET_MODEL),
        ("claude-opus", "Claude Opus", config.CLAUDE_OPUS_MODEL),
        ("claude-haiku", "Claude Haiku", config.CLAUDE_HAIKU_MODEL),
    ):
        available = bool(config.ANTHROPIC_API_KEY and model_name) and not stub
        reason = ""
        if stub:
            reason = "Forced stub mode"
        elif not config.ANTHROPIC_API_KEY:
            reason = "ANTHROPIC_API_KEY is not configured"
        elif not model_name:
            reason = f"The {key} model id is not configured"
        profiles.append(
            ModelProfile(
                key=key,
                label=f"{label} · {model_name}" if model_name else label,
                provider="anthropic",
                model=model_name,
                base_url=config.ANTHROPIC_BASE_URL,
                api_key=config.ANTHROPIC_API_KEY,
                available=available,
                unavailable_reason=reason,
                capabilities={"reasoning": True, "temperature": True, "json_mode": False},
            )
        )

    openai_available = bool(
        config.OPENAI_API_KEY and config.OPENAI_BASE_URL and config.OPENAI_MODEL
    ) and not stub
    reason = ""
    if stub:
        reason = "Forced stub mode"
    elif not (config.OPENAI_API_KEY and config.OPENAI_BASE_URL and config.OPENAI_MODEL):
        reason = "OPENAI_API_KEY / OPENAI_BASE_URL / OPENAI_MODEL are not all configured"
    profiles.append(
        ModelProfile(
            key="openai-compatible",
            label=f"OpenAI-compatible · {config.OPENAI_MODEL or 'unconfigured'}",
            provider="openai-compatible",
            model=config.OPENAI_MODEL,
            base_url=config.OPENAI_BASE_URL,
            api_key=config.OPENAI_API_KEY,
            available=openai_available,
            unavailable_reason=reason,
            capabilities={"json_mode": True, "temperature": True},
        )
    )
    return profiles


def model_profiles() -> list[ModelProfile]:
    return _model_profiles()


def get_model_profile(key: str | None) -> ModelProfile | None:
    if not key:
        return None
    return next((p for p in _model_profiles() if p.key == key), None)


def available_model_profiles() -> list[ModelProfile]:
    return [p for p in _model_profiles() if p.available]


def preferred_model_key() -> str | None:
    profiles = _model_profiles()
    available = [p for p in profiles if p.available]
    if not available:
        return None
    wanted = config.DEFAULT_MODEL_KEY
    if any(p.key == wanted for p in available):
        return wanted
    return available[0].key


def _usage_from_openai(usage: dict[str, Any] | None) -> tuple[int, int, int, int, str]:
    if not usage:
        return 0, 0, 0, 0, "unavailable"
    prompt_tokens = int(usage.get("prompt_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or 0)
    details = usage.get("completion_tokens_details") or {}
    reasoning_tokens = int(details.get("reasoning_tokens") or 0)
    total_tokens = int(usage.get("total_tokens") or (prompt_tokens + completion_tokens))
    return prompt_tokens, completion_tokens, reasoning_tokens, total_tokens, "api"


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
    timeout = httpx.Timeout(config.LLM_TIMEOUT, connect=20.0)
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(url, json=payload, headers=headers)
    except httpx.HTTPError as exc:
        raise LLMError(f"Model request failed: {exc}") from exc
    if response.status_code >= 400:
        raw = response.text[:2000]
        raise LLMError(
            f"Model request returned HTTP {response.status_code}: {raw}",
            status_code=response.status_code,
            raw=raw,
        )
    try:
        return response.json()
    except ValueError as exc:
        raise LLMError("Model response was not JSON", raw=response.text[:2000]) from exc


def _call_openai_compatible(
    profile: ModelProfile,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int,
    request_json: bool,
) -> LLMResult:
    started = time.perf_counter()
    url = profile.base_url.rstrip("/") + "/chat/completions"
    payload: dict[str, Any] = {
        "model": profile.model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "stream": False,
        "max_tokens": max_tokens,
    }
    if profile.capabilities.get("temperature", True):
        payload["temperature"] = temperature
    if request_json and profile.capabilities.get("json_mode", False):
        payload["response_format"] = {"type": "json_object"}
    headers = {
        "Authorization": f"Bearer {profile.api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    try:
        data = _post_json(url, payload, headers)
    except LLMError as exc:
        # Some models/endpoints do not accept response_format. Retry once without
        # it; the error happened before generation so no tokens are wasted.
        if "response_format" in payload and exc.status_code in (400, 422, 404):
            payload.pop("response_format", None)
            data = _post_json(url, payload, headers)
        else:
            raise
    choices = data.get("choices") or []
    message = (choices[0].get("message") if choices else {}) or {}
    text = message.get("content") or ""
    reasoning = message.get("reasoning_content") or ""
    p, c, r, t, source = _usage_from_openai(data.get("usage"))
    return LLMResult(
        text=text,
        reasoning=reasoning,
        prompt_tokens=p,
        completion_tokens=c,
        reasoning_tokens=r,
        total_tokens=t,
        token_source=source,
        model=data.get("model") or profile.model,
        raw=data,
        duration_ms=int((time.perf_counter() - started) * 1000),
    )


def _call_anthropic(
    profile: ModelProfile,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int,
) -> LLMResult:
    started = time.perf_counter()
    url = profile.base_url.rstrip("/") + "/v1/messages"
    payload: dict[str, Any] = {
        "model": profile.model,
        "max_tokens": max_tokens,
        "system": system_prompt,
        "messages": [{"role": "user", "content": user_prompt}],
    }
    if profile.capabilities.get("temperature", True):
        payload["temperature"] = temperature
    headers = {
        "x-api-key": profile.api_key,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    data = _post_json(url, payload, headers)
    text_parts: list[str] = []
    reasoning_parts: list[str] = []
    for block in data.get("content") or []:
        if block.get("type") == "text":
            text_parts.append(block.get("text") or "")
        elif block.get("type") in {"thinking", "reasoning"}:
            reasoning_parts.append(block.get("thinking") or block.get("text") or "")
    usage = data.get("usage") or {}
    prompt_tokens = int(usage.get("input_tokens") or 0)
    completion_tokens = int(usage.get("output_tokens") or 0)
    total_tokens = prompt_tokens + completion_tokens
    source = "api" if usage else "unavailable"
    return LLMResult(
        text="".join(text_parts),
        reasoning="".join(reasoning_parts),
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        reasoning_tokens=0,
        total_tokens=total_tokens,
        token_source=source,
        model=data.get("model") or profile.model,
        raw=data,
        duration_ms=int((time.perf_counter() - started) * 1000),
    )


def call_model(
    model_key: str | None,
    system_prompt: str,
    user_prompt: str,
    *,
    temperature: float = 0.2,
    max_tokens: int | None = None,
    request_json: bool = True,
) -> LLMResult:
    profile = get_model_profile(model_key)
    if profile is None:
        raise LLMError(f"Unknown model profile: {model_key!r}")
    if not profile.available:
        raise LLMError(
            f"Model {profile.key} is not available: {profile.unavailable_reason or 'not configured'}"
        )
    budget = max_tokens or config.MAX_OUTPUT_TOKENS
    if profile.provider in {"deepseek", "openai-compatible"}:
        return _call_openai_compatible(
            profile, system_prompt, user_prompt, temperature, budget, request_json
        )
    if profile.provider == "anthropic":
        return _call_anthropic(profile, system_prompt, user_prompt, temperature, budget)
    raise LLMError(f"Unsupported model provider: {profile.provider}")

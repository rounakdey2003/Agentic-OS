from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, TypeVar

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from app.core.config import settings
from app.core.logging import logger

SchemaT = TypeVar("SchemaT", bound=BaseModel)


@dataclass
class LLMStatusInfo:
    provider: str
    model: str
    configured: bool
    mode: str  # "live_llm" | "development_deterministic_adapter"
    allow_dev_fallback: bool


class BaseLLMProvider(ABC):
    """Abstract provider interface so OpenRouter, OpenAI, or local adapters swap cleanly."""

    provider_name: str
    model_name: str

    @abstractmethod
    def invoke_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        """Execute a prompt and return a parsed JSON dictionary."""

    @abstractmethod
    def health_check(self) -> dict[str, Any]:
        """Verify provider connectivity."""


class OpenAICompatibleProvider(BaseLLMProvider):
    """LangChain ChatOpenAI provider supporting OpenRouter and OpenAI endpoints."""

    def __init__(self, provider_name: str, api_key: str, model_name: str, base_url: str | None = None):
        self.provider_name = provider_name
        self.model_name = model_name
        self._client = ChatOpenAI(
            model=model_name,
            api_key=api_key,
            base_url=base_url,
            temperature=0,
            timeout=35,
            max_retries=1,
        )

    def invoke_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        response = self._client.invoke(
            [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ]
        )
        return extract_json_object(response.content)

    def health_check(self) -> dict[str, Any]:
        try:
            res = self._client.invoke([HumanMessage(content="Reply strictly with: AGENTIC_OS_LLM_OK")])
            return {
                "connected": True,
                "provider": self.provider_name,
                "model": self.model_name,
                "mode": "live_llm",
                "message": "Connected to live LLM provider.",
                "sample_response": str(res.content).strip()[:120],
            }
        except Exception as exc:
            return {
                "connected": False,
                "provider": self.provider_name,
                "model": self.model_name,
                "mode": "unavailable",
                "message": f"LLM provider connection failed: {exc}",
                "sample_response": None,
            }


class DevelopmentDeterministicAdapter(BaseLLMProvider):
    """
    Explicitly labeled development fallback adapter.
    Used ONLY when no live LLM key is configured or provider is unreachable and fallback is allowed.
    Never claims to be a live LLM response.
    """

    def __init__(self):
        self.provider_name = "development_deterministic_adapter"
        self.model_name = "deterministic-rule-parser-v1"

    def invoke_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        raise RuntimeError(
            "DevelopmentDeterministicAdapter requires domain-specific structured handler."
        )

    def health_check(self) -> dict[str, Any]:
        return {
            "connected": True,
            "provider": self.provider_name,
            "model": self.model_name,
            "mode": "development_deterministic_adapter",
            "message": "Using explicitly labeled deterministic development adapter (no external LLM call).",
            "sample_response": "DEV_ADAPTER_READY",
        }


def extract_json_object(raw_text: Any) -> dict[str, Any]:
    if isinstance(raw_text, dict):
        return raw_text
    if isinstance(raw_text, list):
        text = "".join(
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in raw_text
        )
    else:
        text = str(raw_text or "").strip()

    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()
    else:
        brace_match = re.search(r"(\{.*\})", text, flags=re.DOTALL)
        if brace_match:
            text = brace_match.group(1).strip()

    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError("Expected JSON object from LLM response.")
    return parsed


def get_llm_status() -> LLMStatusInfo:
    provider = settings.LLM_PROVIDER
    if provider == "openrouter" and settings.is_openrouter_configured():
        return LLMStatusInfo(
            provider="openrouter",
            model=settings.OPENROUTER_MODEL,
            configured=True,
            mode="live_llm",
            allow_dev_fallback=settings.LLM_ALLOW_DEV_ADAPTER_FALLBACK,
        )
    if provider == "openai" and settings.is_openai_configured():
        return LLMStatusInfo(
            provider="openai",
            model=settings.OPENAI_MODEL,
            configured=True,
            mode="live_llm",
            allow_dev_fallback=settings.LLM_ALLOW_DEV_ADAPTER_FALLBACK,
        )
    if settings.is_openrouter_configured() and provider != "dev_adapter":
        return LLMStatusInfo(
            provider="openrouter",
            model=settings.OPENROUTER_MODEL,
            configured=True,
            mode="live_llm",
            allow_dev_fallback=settings.LLM_ALLOW_DEV_ADAPTER_FALLBACK,
        )
    return LLMStatusInfo(
        provider="development_deterministic_adapter",
        model="deterministic-rule-parser-v1",
        configured=False,
        mode="development_deterministic_adapter",
        allow_dev_fallback=settings.LLM_ALLOW_DEV_ADAPTER_FALLBACK,
    )


def get_llm_provider() -> BaseLLMProvider:
    status_info = get_llm_status()
    if status_info.provider == "openrouter" and settings.is_openrouter_configured():
        return OpenAICompatibleProvider(
            provider_name="openrouter",
            api_key=settings.OPENROUTER_API_KEY,
            model_name=settings.OPENROUTER_MODEL,
            base_url=settings.OPENROUTER_BASE_URL,
        )
    if status_info.provider == "openai" and settings.is_openai_configured():
        return OpenAICompatibleProvider(
            provider_name="openai",
            api_key=settings.OPENAI_API_KEY,
            model_name=settings.OPENAI_MODEL,
        )
    return DevelopmentDeterministicAdapter()


def invoke_structured_with_fallback(
    system_prompt: str,
    user_prompt: str,
    schema_cls: type[SchemaT],
    deterministic_fallback_fn,
) -> tuple[SchemaT, str, str | None]:
    """
    Attempt live LLM structured output via provider abstraction.
    Falls back ONLY if allowed and explicitly returns execution_mode and fallback_reason.
    """
    provider = get_llm_provider()
    if isinstance(provider, DevelopmentDeterministicAdapter):
        if not settings.LLM_ALLOW_DEV_ADAPTER_FALLBACK:
            raise RuntimeError("No live LLM provider configured and dev adapter fallback is disabled.")
        result = deterministic_fallback_fn()
        return schema_cls.model_validate(result), "development_deterministic_adapter", "No live LLM API key configured"

    try:
        raw_dict = provider.invoke_json(system_prompt, user_prompt)
        validated = schema_cls.model_validate(raw_dict)
        return validated, "live_llm", None
    except Exception as exc:
        logger.warning(f"Live LLM invocation failed ({provider.provider_name}): {exc}")
        if not settings.LLM_ALLOW_DEV_ADAPTER_FALLBACK:
            raise
        result = deterministic_fallback_fn()
        return (
            schema_cls.model_validate(result),
            "development_deterministic_adapter",
            f"Live LLM unavailable: {exc}",
        )


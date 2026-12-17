from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Protocol, get_args

import httpx
from pydantic import ValidationError

from app.core.config import Settings, validate_ai_model_name
from app.core.crypto import redact_secret_text
from app.schemas.ai import LLMImpactBriefOutput, ProviderName, RiskLevel
from app.services.ai.prompts import DEFAULT_GEMINI_MODEL

logger = logging.getLogger(__name__)

_shared_http_client: httpx.AsyncClient | None = None
_shared_http_client_loop_id: int | None = None
_shared_http_client_injected: bool = False

_RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})
_MAX_PROVIDER_RESPONSE_BYTES = 1_048_576
_RISK_LEVEL_VALUES: list[str] = list(get_args(RiskLevel))


@dataclass(frozen=True)
class TokenUsage:
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


@dataclass(frozen=True)
class ProviderGenerationResult:
    output: LLMImpactBriefOutput
    usage: TokenUsage
    latency_ms: float


def _build_gemini_response_schema() -> dict[str, Any]:
    return {
        "type": "OBJECT",
        "properties": {
            "risk_level": {
                "type": "STRING",
                "enum": list(_RISK_LEVEL_VALUES),
            },
            "summary": {"type": "STRING"},
            "breaking_risks": {
                "type": "ARRAY",
                "items": {"type": "STRING"},
            },
            "migration_checklist_markdown": {"type": "STRING"},
        },
        "required": [
            "risk_level",
            "summary",
            "breaking_risks",
            "migration_checklist_markdown",
        ],
    }


def _build_openai_response_format() -> dict[str, Any]:
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "impact_brief",
            "strict": True,
            "schema": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "risk_level": {
                        "type": "string",
                        "enum": list(_RISK_LEVEL_VALUES),
                    },
                    "summary": {"type": "string"},
                    "breaking_risks": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "migration_checklist_markdown": {"type": "string"},
                },
                "required": [
                    "risk_level",
                    "summary",
                    "breaking_risks",
                    "migration_checklist_markdown",
                ],
            },
        },
    }


def _safe_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _serialize_user_payload(user_payload: str | dict[str, Any]) -> str:
    return user_payload if isinstance(user_payload, str) else json.dumps(user_payload)


def _parse_provider_json_body(
    provider: str,
    model: str,
    resp: httpx.Response,
) -> dict[str, Any]:
    if len(resp.content) > _MAX_PROVIDER_RESPONSE_BYTES:
        raise AIProviderError(
            provider,
            model,
            f"Response body exceeds {_MAX_PROVIDER_RESPONSE_BYTES} byte limit",
            status_code=resp.status_code,
            retryable=False,
        )
    body = resp.json()
    if not isinstance(body, dict):
        raise AIProviderError(provider, model, "Response body is not a JSON object")
    return body


def _wrap_provider_exception(
    provider: str,
    model: str,
    api_key: str,
    exc: Exception,
) -> AIProviderError:
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return AIProviderError(
            provider,
            model,
            redact_secret_text(str(exc), [api_key]),
            status_code=code,
            retryable=code in _RETRYABLE_STATUS_CODES,
        )
    if isinstance(exc, httpx.HTTPError):
        return AIProviderError(
            provider,
            model,
            redact_secret_text(str(exc), [api_key]),
            retryable=True,
        )
    return AIProviderError(
        provider,
        model,
        redact_secret_text(str(exc), [api_key]),
        retryable=False,
    )


class AIProviderError(Exception):
    def __init__(
        self,
        provider: str,
        model: str,
        reason: str,
        *,
        status_code: int | None = None,
        retryable: bool = False,
    ) -> None:
        self.provider = provider
        self.model = model
        self.reason = reason
        self.status_code = status_code
        self.retryable = retryable
        super().__init__(f"{provider} ({model}) failed: {reason}")


def get_ai_http_client() -> httpx.AsyncClient:
    global _shared_http_client, _shared_http_client_loop_id, _shared_http_client_injected
    if _shared_http_client_injected and _shared_http_client is not None:
        return _shared_http_client

    try:
        loop_id: int | None = id(asyncio.get_running_loop())
    except RuntimeError:
        loop_id = None

    if (
        _shared_http_client is None
        or _shared_http_client.is_closed
        or (_shared_http_client_loop_id is not None and _shared_http_client_loop_id != loop_id)
    ):
        _shared_http_client = httpx.AsyncClient(
            limits=httpx.Limits(max_connections=50, max_keepalive_connections=20),
            follow_redirects=False,
        )
        _shared_http_client_loop_id = loop_id
        _shared_http_client_injected = False
    return _shared_http_client


def set_ai_http_client(client: httpx.AsyncClient | None) -> None:
    global _shared_http_client, _shared_http_client_loop_id, _shared_http_client_injected
    _shared_http_client = client
    _shared_http_client_loop_id = None
    _shared_http_client_injected = client is not None


async def close_ai_http_client() -> None:
    global _shared_http_client, _shared_http_client_loop_id, _shared_http_client_injected
    client = _shared_http_client
    _shared_http_client = None
    _shared_http_client_loop_id = None
    _shared_http_client_injected = False
    if client is not None and not client.is_closed:
        await client.aclose()


class LLMProvider(Protocol):
    name: ProviderName
    model: str

    async def generate(
        self,
        system_prompt: str,
        user_payload: str | dict[str, Any],
        *,
        timeout: float,
    ) -> LLMImpactBriefOutput: ...


class GeminiProvider:
    _RESPONSE_SCHEMA: dict[str, Any] = _build_gemini_response_schema()

    def __init__(
        self,
        api_key: str,
        model: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self.name: ProviderName = "gemini"
        self.model = validate_ai_model_name(model, field_name="Gemini model")
        self._client = client

    async def generate_with_metadata(
        self,
        system_prompt: str,
        user_payload: str | dict[str, Any],
        *,
        timeout: float,
    ) -> ProviderGenerationResult:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        client = self._client or get_ai_http_client()
        user_text = _serialize_user_payload(user_payload)
        t0 = time.perf_counter()

        try:
            resp = await client.post(
                url,
                headers={
                    "x-goog-api-key": self._api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "system_instruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"parts": [{"text": user_text}]}],
                    "generationConfig": {
                        "responseMimeType": "application/json",
                        "responseSchema": self._RESPONSE_SCHEMA,
                    },
                },
                timeout=httpx.Timeout(timeout, connect=min(10.0, timeout)),
                follow_redirects=False,
            )
            resp.raise_for_status()
            body = _parse_provider_json_body("gemini", self.model, resp)

            candidates = body.get("candidates")
            if not isinstance(candidates, list) or not candidates:
                prompt_feedback = body.get("promptFeedback")
                block_reason = (
                    prompt_feedback.get("blockReason")
                    if isinstance(prompt_feedback, dict)
                    else None
                )
                msg = (
                    f"Empty candidates (blockReason={block_reason})"
                    if block_reason
                    else "Empty candidates in response"
                )
                raise AIProviderError("gemini", self.model, msg)

            first = candidates[0]
            if not isinstance(first, dict):
                raise AIProviderError("gemini", self.model, "Invalid candidate payload")
            finish_reason = first.get("finishReason")
            content = first.get("content")
            parts = content.get("parts") if isinstance(content, dict) else None
            if not isinstance(parts, list) or not parts:
                raise AIProviderError(
                    "gemini",
                    self.model,
                    f"Missing content parts (finishReason={finish_reason})",
                )
            text_chunks = [
                part.get("text", "")
                for part in parts
                if isinstance(part, dict)
                and part.get("thought") is not True
                and isinstance(part.get("text"), str)
            ]
            text_out = "".join(text_chunks).strip()
            if not text_out:
                raise AIProviderError(
                    "gemini",
                    self.model,
                    f"Empty text response (finishReason={finish_reason})",
                )

            output = LLMImpactBriefOutput.model_validate_json(text_out)
            usage_raw = body.get("usageMetadata")
            usage = (
                TokenUsage(
                    prompt_tokens=_safe_int(usage_raw.get("promptTokenCount")),
                    completion_tokens=_safe_int(usage_raw.get("candidatesTokenCount")),
                    total_tokens=_safe_int(usage_raw.get("totalTokenCount")),
                )
                if isinstance(usage_raw, dict)
                else TokenUsage()
            )
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return ProviderGenerationResult(output=output, usage=usage, latency_ms=latency_ms)
        except AIProviderError:
            raise
        except (httpx.HTTPError, ValueError, KeyError, TypeError, ValidationError) as exc:
            raise _wrap_provider_exception("gemini", self.model, self._api_key, exc) from exc

    async def generate(
        self,
        system_prompt: str,
        user_payload: str | dict[str, Any],
        *,
        timeout: float,
    ) -> LLMImpactBriefOutput:
        result = await self.generate_with_metadata(
            system_prompt,
            user_payload,
            timeout=timeout,
        )
        return result.output


class OpenAIProvider:
    _RESPONSE_FORMAT: dict[str, Any] = _build_openai_response_format()

    def __init__(
        self,
        api_key: str,
        model: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self.name: ProviderName = "openai"
        self.model = validate_ai_model_name(model, field_name="OpenAI model")
        self._client = client

    async def generate_with_metadata(
        self,
        system_prompt: str,
        user_payload: str | dict[str, Any],
        *,
        timeout: float,
    ) -> ProviderGenerationResult:
        client = self._client or get_ai_http_client()
        user_text = _serialize_user_payload(user_payload)
        t0 = time.perf_counter()

        try:
            resp = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "response_format": self._RESPONSE_FORMAT,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_text},
                    ],
                },
                timeout=httpx.Timeout(timeout, connect=min(10.0, timeout)),
                follow_redirects=False,
            )
            resp.raise_for_status()
            body = _parse_provider_json_body("openai", self.model, resp)

            choices = body.get("choices")
            if not isinstance(choices, list) or not choices:
                raise AIProviderError("openai", self.model, "Empty choices in response")

            first = choices[0]
            if not isinstance(first, dict):
                raise AIProviderError("openai", self.model, "Invalid choice payload")
            finish_reason = first.get("finish_reason")
            message = first.get("message")
            if not isinstance(message, dict):
                raise AIProviderError("openai", self.model, "Missing message in response")

            refusal = message.get("refusal")
            if refusal:
                raise AIProviderError("openai", self.model, f"Model refused request: {refusal}")

            content = message.get("content")
            if not isinstance(content, str) or not content.strip():
                if finish_reason == "content_filter":
                    raise AIProviderError(
                        "openai",
                        self.model,
                        "Response blocked by content_filter",
                    )
                raise AIProviderError(
                    "openai",
                    self.model,
                    f"Empty message content (finish_reason={finish_reason})",
                )

            output = LLMImpactBriefOutput.model_validate_json(content)
            usage_raw = body.get("usage")
            usage = (
                TokenUsage(
                    prompt_tokens=_safe_int(usage_raw.get("prompt_tokens")),
                    completion_tokens=_safe_int(usage_raw.get("completion_tokens")),
                    total_tokens=_safe_int(usage_raw.get("total_tokens")),
                )
                if isinstance(usage_raw, dict)
                else TokenUsage()
            )
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return ProviderGenerationResult(output=output, usage=usage, latency_ms=latency_ms)
        except AIProviderError:
            raise
        except (httpx.HTTPError, ValueError, KeyError, TypeError, ValidationError) as exc:
            raise _wrap_provider_exception("openai", self.model, self._api_key, exc) from exc

    async def generate(
        self,
        system_prompt: str,
        user_payload: str | dict[str, Any],
        *,
        timeout: float,
    ) -> LLMImpactBriefOutput:
        result = await self.generate_with_metadata(
            system_prompt,
            user_payload,
            timeout=timeout,
        )
        return result.output


def build_provider_chain(
    settings: Settings,
    *,
    client: httpx.AsyncClient | None = None,
) -> list[LLMProvider]:
    if settings.AI_PROVIDER == "heuristic":
        return []

    gemini_key = (settings.GEMINI_API_KEY or "").strip()
    openai_key = (settings.OPENAI_API_KEY or "").strip()
    gemini_model = settings.GEMINI_MODEL or DEFAULT_GEMINI_MODEL

    if settings.AI_PROVIDER == "gemini":
        if not gemini_key:
            return []
        return [GeminiProvider(gemini_key, gemini_model, client=client)]

    if settings.AI_PROVIDER == "openai":
        if not openai_key:
            return []
        return [OpenAIProvider(openai_key, settings.OPENAI_MODEL, client=client)]

    chain: list[LLMProvider] = []
    if gemini_key:
        chain.append(GeminiProvider(gemini_key, gemini_model, client=client))
    if openai_key:
        chain.append(OpenAIProvider(openai_key, settings.OPENAI_MODEL, client=client))
    return chain

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Protocol

import httpx
from pydantic import ValidationError

from app.core.config import Settings, validate_ai_model_name
from app.core.crypto import redact_secret_text
from app.schemas.ai import LLMImpactBriefOutput

logger = logging.getLogger(__name__)

_shared_http_client: httpx.AsyncClient | None = None
_shared_http_client_loop_id: int | None = None
_shared_http_client_injected: bool = False


class AIProviderError(Exception):
    def __init__(
        self,
        provider: str,
        model: str,
        reason: str,
        *,
        status_code: int | None = None,
    ) -> None:
        self.provider = provider
        self.model = model
        self.reason = reason
        self.status_code = status_code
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
    name: str
    model: str

    async def generate(
        self,
        system_prompt: str,
        user_payload: dict[str, Any],
        *,
        timeout: float,
    ) -> LLMImpactBriefOutput: ...


class GeminiProvider:
    _RESPONSE_SCHEMA: dict[str, Any] = {
        "type": "OBJECT",
        "properties": {
            "risk_level": {
                "type": "STRING",
                "enum": ["Low", "Medium", "High", "Critical"],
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

    def __init__(
        self,
        api_key: str,
        model: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self.name = "gemini"
        self.model = validate_ai_model_name(model, field_name="Gemini model")
        self._client = client

    async def generate(
        self,
        system_prompt: str,
        user_payload: dict[str, Any],
        *,
        timeout: float,
    ) -> LLMImpactBriefOutput:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        client = self._client or get_ai_http_client()

        try:
            resp = await client.post(
                url,
                headers={
                    "x-goog-api-key": self._api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "system_instruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"parts": [{"text": json.dumps(user_payload)}]}],
                    "generationConfig": {
                        "responseMimeType": "application/json",
                        "responseSchema": self._RESPONSE_SCHEMA,
                    },
                },
                timeout=timeout,
            )
            resp.raise_for_status()
            body = resp.json()
            if not isinstance(body, dict):
                raise AIProviderError("gemini", self.model, "Response body is not a JSON object")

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
                if isinstance(part, dict) and isinstance(part.get("text"), str)
            ]
            text_out = "".join(text_chunks).strip()
            if not text_out:
                raise AIProviderError(
                    "gemini",
                    self.model,
                    f"Empty text response (finishReason={finish_reason})",
                )

            return LLMImpactBriefOutput.model_validate_json(text_out)
        except AIProviderError:
            raise
        except httpx.HTTPStatusError as exc:
            raise AIProviderError(
                "gemini",
                self.model,
                redact_secret_text(str(exc), [self._api_key]),
                status_code=exc.response.status_code,
            ) from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(
                "gemini",
                self.model,
                redact_secret_text(str(exc), [self._api_key]),
            ) from exc
        except (ValueError, KeyError, TypeError, ValidationError) as exc:
            raise AIProviderError(
                "gemini",
                self.model,
                redact_secret_text(str(exc), [self._api_key]),
            ) from exc


class OpenAIProvider:
    _RESPONSE_FORMAT: dict[str, Any] = {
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
                        "enum": ["Low", "Medium", "High", "Critical"],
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

    def __init__(
        self,
        api_key: str,
        model: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self.name = "openai"
        self.model = validate_ai_model_name(model, field_name="OpenAI model")
        self._client = client

    async def generate(
        self,
        system_prompt: str,
        user_payload: dict[str, Any],
        *,
        timeout: float,
    ) -> LLMImpactBriefOutput:
        client = self._client or get_ai_http_client()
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
                        {"role": "user", "content": json.dumps(user_payload)},
                    ],
                },
                timeout=timeout,
            )
            resp.raise_for_status()
            body = resp.json()
            if not isinstance(body, dict):
                raise AIProviderError("openai", self.model, "Response body is not a JSON object")

            choices = body.get("choices")
            if not isinstance(choices, list) or not choices:
                raise AIProviderError("openai", self.model, "Empty choices in response")

            first = choices[0]
            if not isinstance(first, dict):
                raise AIProviderError("openai", self.model, "Invalid choice payload")
            message = first.get("message")
            if not isinstance(message, dict):
                raise AIProviderError("openai", self.model, "Missing message in response")

            refusal = message.get("refusal")
            if refusal:
                raise AIProviderError("openai", self.model, f"Model refused request: {refusal}")

            content = message.get("content")
            if not isinstance(content, str) or not content.strip():
                raise AIProviderError(
                    "openai",
                    self.model,
                    f"Empty message content (finish_reason={first.get('finish_reason')})",
                )

            return LLMImpactBriefOutput.model_validate_json(content)
        except AIProviderError:
            raise
        except httpx.HTTPStatusError as exc:
            raise AIProviderError(
                "openai",
                self.model,
                redact_secret_text(str(exc), [self._api_key]),
                status_code=exc.response.status_code,
            ) from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(
                "openai",
                self.model,
                redact_secret_text(str(exc), [self._api_key]),
            ) from exc
        except (ValueError, KeyError, TypeError, ValidationError) as exc:
            raise AIProviderError(
                "openai",
                self.model,
                redact_secret_text(str(exc), [self._api_key]),
            ) from exc


def _resolve_gemini_model(settings: Settings, spec_meta: dict[str, Any]) -> str:
    if settings.GEMINI_MODEL:
        return settings.GEMINI_MODEL
    if "model" in spec_meta:
        try:
            return validate_ai_model_name(spec_meta["model"], field_name="spec Gemini model")
        except ValueError:
            logger.warning(
                "Invalid model name in impact-analyst spec; falling back to gemini-2.5-flash"
            )
            return "gemini-2.5-flash"
    return "gemini-2.5-flash"


def build_provider_chain(
    settings: Settings,
    spec_meta: dict[str, Any],
    *,
    client: httpx.AsyncClient | None = None,
) -> list[LLMProvider]:
    if settings.AI_PROVIDER == "heuristic":
        return []

    gemini_key = (settings.GEMINI_API_KEY or "").strip()
    openai_key = (settings.OPENAI_API_KEY or "").strip()

    if settings.AI_PROVIDER == "gemini":
        if not gemini_key:
            return []
        return [
            GeminiProvider(
                gemini_key,
                _resolve_gemini_model(settings, spec_meta),
                client=client,
            )
        ]

    if settings.AI_PROVIDER == "openai":
        if not openai_key:
            return []
        return [OpenAIProvider(openai_key, settings.OPENAI_MODEL, client=client)]

    chain: list[LLMProvider] = []
    if gemini_key:
        chain.append(
            GeminiProvider(
                gemini_key,
                _resolve_gemini_model(settings, spec_meta),
                client=client,
            )
        )
    if openai_key:
        chain.append(OpenAIProvider(openai_key, settings.OPENAI_MODEL, client=client))
    return chain

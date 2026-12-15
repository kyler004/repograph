from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import get_args

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.core.redis_client import reset_shared_redis_client, set_shared_redis_client
from app.main import app
from app.schemas.ai import RiskLevel
from app.services.ai.guardrails import (
    acquire_llm_slot,
    get_ai_redis_client,
    is_provider_circuit_open,
    record_provider_failure,
    record_provider_success,
    reset_ai_guardrails_state,
    set_ai_redis_client,
)
from app.services.ai.heuristic import compute_subgraph_stats
from app.services.ai.prompt_builder import (
    build_impact_brief_prompt,
    sanitize_signature_for_llm,
    sanitize_text_for_llm,
)
from app.services.ai.prompts import PROMPT_VERSION
from app.services.ai.providers import (
    GeminiProvider,
    OpenAIProvider,
    set_ai_http_client,
)
from tests.test_ai_phase2 import _make_edge, _make_node, _make_subgraph


async def _seed_billing_invoice_node(
    admin_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
) -> str:
    r1 = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "billing-api",
            "git_url": fixture_git_repos["billing_api"].as_uri(),
            "default_branch": "main",
        },
    )
    assert r1.status_code == 201, r1.text
    search_resp = await admin_client.get("/api/v1/symbols/search", params={"q": "create_invoice"})
    assert search_resp.status_code == 200
    return next(n["id"] for n in search_resp.json() if n["name"] == "create_invoice")


@pytest.mark.asyncio
async def test_shared_redis_delegation_and_scaled_slot_lease(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sentinel = object()
    set_shared_redis_client(sentinel)
    try:
        assert get_ai_redis_client() is sentinel

        override = object()
        set_ai_redis_client(override)
        assert get_ai_redis_client() is override

        set_ai_redis_client(None)
        assert get_ai_redis_client() is sentinel
    finally:
        reset_ai_guardrails_state()
        reset_shared_redis_client()

    captured_eval_args: list[tuple] = []

    class SlotRedis:
        async def eval(self, _script: str, _numkeys: int, *args) -> int:
            captured_eval_args.append(args)
            return 1

        async def zrem(self, _key: str, _member: str) -> int:
            return 1

    monkeypatch.setenv("AI_TIMEOUT_SECONDS", "25")
    get_settings.cache_clear()
    set_ai_redis_client(SlotRedis())
    try:
        async with acquire_llm_slot(wait_timeout=1.0, provider_count=2):
            pass
    finally:
        reset_ai_guardrails_state()

    assert len(captured_eval_args) == 1
    _slot_key, now_ts, _limit, expire_at, _token, ttl_seconds = captured_eval_args[0]
    assert expire_at - now_ts == pytest.approx(65.0, abs=1.0)
    assert ttl_seconds == 70


def test_provider_response_schemas_derive_from_risk_level_enum() -> None:
    expected = list(get_args(RiskLevel))
    assert GeminiProvider._RESPONSE_SCHEMA["properties"]["risk_level"]["enum"] == expected
    assert (
        OpenAIProvider._RESPONSE_FORMAT["json_schema"]["schema"]["properties"]["risk_level"]["enum"]
        == expected
    )


@pytest.mark.asyncio
async def test_provider_thinking_parts_and_token_usage_extraction() -> None:
    gemini_secret = "AIzaSyThinkingSecret999"

    def gemini_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {
                            "parts": [
                                {"thought": True, "text": "{not valid json internal thinking}"},
                                {
                                    "text": json.dumps(
                                        {
                                            "risk_level": "Medium",
                                            "summary": "Filtered thinking part cleanly.",
                                            "breaking_risks": ["Risk 1"],
                                            "migration_checklist_markdown": "- [ ] Item 1",
                                        }
                                    )
                                },
                            ]
                        },
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 310,
                    "candidatesTokenCount": 85,
                    "totalTokenCount": 395,
                },
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(gemini_handler)) as client:
        gem = GeminiProvider(gemini_secret, "gemini-2.5-flash", client=client)
        res = await gem.generate_with_metadata("system", {"k": "v"}, timeout=5.0)
        assert res.output.risk_level == "Medium"
        assert res.output.summary == "Filtered thinking part cleanly."
        assert res.usage.prompt_tokens == 310
        assert res.usage.completion_tokens == 85
        assert res.usage.total_tokens == 395
        assert res.latency_ms >= 0.0

    openai_secret = "sk-usage-openai-key-123"

    def openai_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps(
                                {
                                    "risk_level": "Low",
                                    "summary": "OpenAI usage ok.",
                                    "breaking_risks": [],
                                    "migration_checklist_markdown": "- [ ] Verify",
                                }
                            )
                        },
                    }
                ],
                "usage": {
                    "prompt_tokens": 200,
                    "completion_tokens": 55,
                    "total_tokens": 255,
                },
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(openai_handler)) as client:
        oai = OpenAIProvider(openai_secret, "gpt-4o-mini", client=client)
        res = await oai.generate_with_metadata("system", "hello", timeout=5.0)
        assert res.output.summary == "OpenAI usage ok."
        assert res.usage.prompt_tokens == 200
        assert res.usage.completion_tokens == 55
        assert res.usage.total_tokens == 255


def test_extended_secret_scrubbing_and_change_description_redaction() -> None:
    ts_sig = (
        'const cfg = { apiKey: "myApiKeySecret999", clientSecret: "cs_val_12345", '
        'accessToken: "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U", '
        'slack: "xoxb-1234567890-abcdef" }'
    )
    scrubbed_sig = sanitize_signature_for_llm(ts_sig)
    assert scrubbed_sig is not None
    for secret in ("myApiKeySecret999", "cs_val_12345", "dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U", "xoxb-1234567890-abcdef"):
        assert secret not in scrubbed_sig
    assert "***REDACTED***" in scrubbed_sig

    pem_text = "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n-----END RSA PRIVATE KEY-----"
    assert "BEGIN RSA PRIVATE KEY" not in sanitize_text_for_llm(pem_text)

    target = _make_node("billing-api", "app/routes.py", "pay_invoice", depth=0)
    caller = _make_node("web-portal", "src/pay.ts", "submitPay", depth=1)
    subgraph = _make_subgraph([target, caller], [_make_edge(caller, target, is_cross_repo=True)])
    stats = compute_subgraph_stats(target, subgraph, "both")

    _sys, user_msg = build_impact_brief_prompt(
        target=target,
        subgraph=subgraph,
        stats=stats,
        direction="both",
        depth=3,
        max_nodes=250,
        change_description='Rotate key to sk-proj-supersecretkey123 and password: "DbPassword!99"',
    )
    assert "sk-proj-supersecretkey123" not in user_msg
    assert "DbPassword!99" not in user_msg
    assert "***REDACTED***" in user_msg


@pytest.mark.asyncio
async def test_circuit_breaker_trips_skips_and_recovers(
    admin_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    node_id = await _seed_billing_invoice_node(admin_client, fixture_git_repos)
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyCircuitKey")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-circuit-openai")
    monkeypatch.setenv("AI_CIRCUIT_BREAKER_THRESHOLD", "2")
    monkeypatch.setenv("AI_CIRCUIT_BREAKER_COOLDOWN_SECONDS", "60")
    get_settings.cache_clear()

    # Non-retryable 200 OK validation errors must NOT trip circuit breaker
    calls = {"gemini": 0, "openai": 0, "gemini_bad_json": True}

    def handler(request: httpx.Request) -> httpx.Response:
        if "generativelanguage.googleapis.com" in str(request.url):
            calls["gemini"] += 1
            if calls["gemini_bad_json"]:
                return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{bad"}]}}]})
            return httpx.Response(503, json={"error": "gemini down"})
        calls["openai"] += 1
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps(
                                {
                                    "risk_level": "High",
                                    "summary": "OpenAI healthy.",
                                    "breaking_risks": [],
                                    "migration_checklist_markdown": "- [ ] Verify",
                                }
                            )
                        },
                    }
                ]
            },
        )

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    set_ai_http_client(mock_client)
    try:
        # 2 non-retryable JSON schema errors do not open Gemini circuit
        for idx in range(2):
            r = await admin_client.post(
                "/api/v1/ai/impact-brief",
                json={"node_id": node_id, "change_description": f"schema-{idx}"},
            )
            assert r.status_code == 200
            assert r.json()["provider"] == "openai"
        assert await is_provider_circuit_open("gemini") is False

        # Switch Gemini to retryable 503 outage; 2 failures trip Gemini circuit
        calls["gemini_bad_json"] = False
        for idx in range(2):
            r = await admin_client.post(
                "/api/v1/ai/impact-brief",
                json={"node_id": node_id, "change_description": f"outage-{idx}"},
            )
            assert r.status_code == 200
            assert r.json()["provider"] == "openai"

        assert await is_provider_circuit_open("gemini") is True
        gemini_calls_at_trip = calls["gemini"]

        # Next request skips Gemini completely and goes straight to OpenAI
        r_skipped = await admin_client.post(
            "/api/v1/ai/impact-brief",
            json={"node_id": node_id, "change_description": "after-trip"},
        )
        assert r_skipped.status_code == 200
        assert r_skipped.json()["provider"] == "openai"
        assert calls["gemini"] == gemini_calls_at_trip

        # Recording success clears circuit
        await record_provider_success("gemini")
        assert await is_provider_circuit_open("gemini") is False
    finally:
        set_ai_http_client(None)
        await mock_client.aclose()


@pytest.mark.asyncio
async def test_circuit_breaker_redis_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    class MemoryCapableRedis:
        def __init__(self) -> None:
            self.store: dict[str, str] = {}

        async def get(self, key: str) -> str | None:
            return self.store.get(key)

        async def incr(self, key: str) -> int:
            nxt = int(self.store.get(key, "0")) + 1
            self.store[key] = str(nxt)
            return nxt

        async def expire(self, _key: str, _ttl: int) -> bool:
            return True

        async def setex(self, key: str, _ttl: int, value: str) -> None:
            self.store[key] = value

        async def delete(self, *keys: str) -> int:
            removed = 0
            for k in keys:
                if self.store.pop(k, None) is not None:
                    removed += 1
            return removed

    monkeypatch.setenv("AI_CIRCUIT_BREAKER_THRESHOLD", "2")
    monkeypatch.setenv("AI_CIRCUIT_BREAKER_COOLDOWN_SECONDS", "60")
    get_settings.cache_clear()
    redis_mock = MemoryCapableRedis()
    set_ai_redis_client(redis_mock)
    try:
        assert await is_provider_circuit_open("gemini") is False
        assert await record_provider_failure("gemini") is False
        assert await record_provider_failure("gemini") is True
        assert await is_provider_circuit_open("gemini") is True
        assert redis_mock.store.get("ai:cb:v1:open:gemini") == "1"
        await record_provider_success("gemini")
        assert await is_provider_circuit_open("gemini") is False
    finally:
        reset_ai_guardrails_state()


@pytest.mark.asyncio
async def test_singleflight_coalescing_and_cache_ttl_zero_bypass(
    admin_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    node_id = await _seed_billing_invoice_node(admin_client, fixture_git_repos)
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyCoalesceKey")
    monkeypatch.setenv("AI_CACHE_TTL_SECONDS", "300")
    get_settings.cache_clear()

    call_count = 0
    in_flight = asyncio.Event()
    allow_finish = asyncio.Event()

    async def slow_handler(_req: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        in_flight.set()
        await allow_finish.wait()
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "risk_level": "High",
                                            "summary": "Coalesced LLM response.",
                                            "breaking_risks": ["Risk X"],
                                            "migration_checklist_markdown": "- [ ] Item X",
                                        }
                                    )
                                }
                            ]
                        },
                    }
                ]
            },
        )

    transport = ASGITransport(app=app)
    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(slow_handler))
    set_ai_http_client(mock_client)
    try:
        async with (
            AsyncClient(transport=transport, base_url="http://test", headers=admin_client.headers) as c1,
            AsyncClient(transport=transport, base_url="http://test", headers=admin_client.headers) as c2,
        ):
            t1 = asyncio.create_task(
                c1.post("/api/v1/ai/impact-brief", json={"node_id": node_id, "direction": "both", "depth": 3})
            )
            await asyncio.wait_for(in_flight.wait(), timeout=2.0)
            t2 = asyncio.create_task(
                c2.post("/api/v1/ai/impact-brief", json={"node_id": node_id, "direction": "both", "depth": 3})
            )
            await asyncio.sleep(0.05)
            allow_finish.set()
            r1, r2 = await asyncio.gather(t1, t2)
            assert r1.status_code == 200 and r2.status_code == 200
            assert r1.json()["summary"] == "Coalesced LLM response."
            assert r2.json()["summary"] == "Coalesced LLM response."
            assert call_count == 1

        # With AI_CACHE_TTL_SECONDS=0, singleflight coalescing is bypassed
        monkeypatch.setenv("AI_CACHE_TTL_SECONDS", "0")
        get_settings.cache_clear()
        call_count = 0

        async def fast_handler(_req: httpx.Request) -> httpx.Response:
            nonlocal call_count
            call_count += 1
            await asyncio.sleep(0.03)
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "finishReason": "STOP",
                            "content": {
                                "parts": [
                                    {
                                        "text": json.dumps(
                                            {
                                                "risk_level": "Low",
                                                "summary": f"Uncached call {call_count}",
                                                "breaking_risks": [],
                                                "migration_checklist_markdown": "- [ ] Ok",
                                            }
                                        )
                                    }
                                ]
                            },
                        }
                    ]
                },
            )

        mock_fast = httpx.AsyncClient(transport=httpx.MockTransport(fast_handler))
        set_ai_http_client(mock_fast)
        try:
            async with (
                AsyncClient(transport=transport, base_url="http://test", headers=admin_client.headers) as c1,
                AsyncClient(transport=transport, base_url="http://test", headers=admin_client.headers) as c2,
            ):
                r3, r4 = await asyncio.gather(
                    c1.post("/api/v1/ai/impact-brief", json={"node_id": node_id, "change_description": "uncached"}),
                    c2.post("/api/v1/ai/impact-brief", json={"node_id": node_id, "change_description": "uncached"}),
                )
                assert r3.status_code == 200 and r4.status_code == 200
                assert call_count == 2
        finally:
            await mock_fast.aclose()
    finally:
        allow_finish.set()
        set_ai_http_client(None)
        await mock_client.aclose()


@pytest.mark.asyncio
async def test_structured_telemetry_and_no_secret_leakage(
    admin_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    node_id = await _seed_billing_invoice_node(admin_client, fixture_git_repos)
    secret_key = "AIzaSyTelemetrySecret777"
    secret_change = "Sensitive internal refactor note DO_NOT_LOG_CHANGE"
    monkeypatch.setenv("GEMINI_API_KEY", secret_key)
    get_settings.cache_clear()

    def handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "risk_level": "Medium",
                                            "summary": "Telemetry OK.",
                                            "breaking_risks": [],
                                            "migration_checklist_markdown": "- [ ] Done",
                                        }
                                    )
                                }
                            ]
                        },
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 144,
                    "candidatesTokenCount": 42,
                    "totalTokenCount": 186,
                },
            },
        )

    caplog.set_level(logging.INFO, logger="app.services.impact_brief_service")
    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    set_ai_http_client(mock_client)
    try:
        r = await admin_client.post(
            "/api/v1/ai/impact-brief",
            json={"node_id": node_id, "change_description": secret_change},
        )
        assert r.status_code == 200
    finally:
        set_ai_http_client(None)
        await mock_client.aclose()

    events = []
    for rec in caplog.records:
        if rec.name == "app.services.impact_brief_service":
            try:
                parsed = json.loads(rec.getMessage())
                if parsed.get("event") == "ai_impact_brief":
                    events.append(parsed)
            except json.JSONDecodeError:
                pass

    assert len(events) == 1
    ev = events[0]
    assert ev["provider"] == "gemini"
    assert ev["model"] == "gemini-2.5-flash"
    assert ev["prompt_tokens"] == 144
    assert ev["completion_tokens"] == 42
    assert ev["total_tokens"] == 186
    assert ev["cache_hit"] is False
    assert ev["coalesced"] is False
    assert isinstance(ev["latency_ms"], float)
    assert secret_key not in caplog.text
    assert secret_change not in caplog.text


@pytest.mark.asyncio
async def test_ai_status_endpoint_auth_and_circuit_reporting(
    anon_client: AsyncClient,
    admin_client: AsyncClient,
    viewer_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    anon_resp = await anon_client.get("/api/v1/ai/status")
    assert anon_resp.status_code == 401

    monkeypatch.setenv("AI_PROVIDER", "auto")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyStatusSecretValue")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-status-secret-value")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4o-mini")
    monkeypatch.setenv("AI_CIRCUIT_BREAKER_THRESHOLD", "1")
    get_settings.cache_clear()

    await record_provider_failure("gemini")

    for client in (viewer_client, admin_client):
        resp = await client.get("/api/v1/ai/status")
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["mode"] == "auto"
        assert data["effective_mode"] == "llm"
        assert data["fallback_mode"] == "heuristic"
        assert data["prompt_version"] == PROMPT_VERSION
        assert data["max_nodes_default"] == 250
        assert [p["provider"] for p in data["configured_providers"]] == ["gemini", "openai"]
        assert data["configured_providers"][0]["circuit_open"] is True
        assert data["configured_providers"][1]["circuit_open"] is False
        assert "AIzaSyStatusSecretValue" not in resp.text
        assert "sk-status-secret-value" not in resp.text

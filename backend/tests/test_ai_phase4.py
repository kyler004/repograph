from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path

import httpx
import pytest
from httpx import AsyncClient
from pydantic import ValidationError

from app.core.config import get_settings
from app.schemas.ai import ImpactBriefResponse, LLMImpactBriefOutput
from app.services.ai.guardrails import (
    coalesce_brief_generation,
    get_provider_circuit_state,
    record_provider_failure,
    reset_ai_guardrails_state,
    set_ai_redis_client,
)
from app.services.ai.heuristic import compute_subgraph_stats
from app.services.ai.prompt_builder import (
    PROMPT_MAX_CONTEXT_CHARS,
    build_impact_brief_prompt,
)
from app.services.ai.providers import (
    AIProviderError,
    GeminiProvider,
    OpenAIProvider,
    get_ai_http_client,
    set_ai_http_client,
)
from tests.test_ai_phase2 import _make_edge, _make_node, _make_subgraph
from tests.test_ai_phase3 import _seed_billing_invoice_node


def _sample_brief(summary: str = "Coalesced brief") -> ImpactBriefResponse:
    return ImpactBriefResponse(
        node_id=uuid.uuid4(),
        qualified_name="billing-api:app/routes.py:create_invoice",
        risk_level="High",
        source_mode="llm",
        provider="gemini",
        model="gemini-2.5-flash",
        summary=summary,
        impacted_repositories=[],
        breaking_risks=[],
        migration_checklist_markdown="- [ ] Verify",
        total_impacted_nodes=1,
        cross_repo_edges=0,
        truncated=False,
        cached=False,
    )


@pytest.mark.asyncio
async def test_singleflight_leader_cancellation_isolates_waiters_and_cancels_when_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AI_CACHE_TTL_SECONDS", "300")
    get_settings.cache_clear()
    reset_ai_guardrails_state()

    try:
        # 1. Leader cancellation does NOT fail a second active waiter
        started = asyncio.Event()
        release = asyncio.Event()
        call_count = 0

        async def factory_ok() -> ImpactBriefResponse:
            nonlocal call_count
            call_count += 1
            started.set()
            await release.wait()
            return _sample_brief("Survived leader cancel")

        t1 = asyncio.create_task(coalesce_brief_generation("k1", factory_ok))
        await asyncio.wait_for(started.wait(), timeout=2.0)
        t2 = asyncio.create_task(coalesce_brief_generation("k1", factory_ok))
        await asyncio.sleep(0.02)

        t1.cancel()
        with pytest.raises(asyncio.CancelledError):
            await t1

        release.set()
        res2, coalesced2 = await t2
        assert coalesced2 is True
        assert res2.summary == "Survived leader cancel"
        assert call_count == 1

        # 2. Cancelling the sole remaining caller cancels the underlying coroutine
        started2 = asyncio.Event()
        upstream_cancelled = asyncio.Event()

        async def factory_cancellable() -> ImpactBriefResponse:
            started2.set()
            try:
                await asyncio.sleep(30.0)
            except asyncio.CancelledError:
                upstream_cancelled.set()
                raise
            return _sample_brief("unreachable")

        t3 = asyncio.create_task(coalesce_brief_generation("k2", factory_cancellable))
        await asyncio.wait_for(started2.wait(), timeout=2.0)
        t3.cancel()
        with pytest.raises(asyncio.CancelledError):
            await t3
        await asyncio.wait_for(upstream_cancelled.wait(), timeout=2.0)
    finally:
        reset_ai_guardrails_state()


@pytest.mark.asyncio
async def test_atomic_lua_circuit_breaker_and_retry_after_ttl(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class LuaRedis:
        def __init__(self) -> None:
            self.counts: dict[str, int] = {}
            self.open: dict[str, int] = {}
            self.eval_calls = 0

        async def eval(self, _script: str, _numkeys: int, fail_key: str, open_key: str, _exp: int, threshold: int, cooldown: int) -> int:
            self.eval_calls += 1
            nxt = self.counts.get(fail_key, 0) + 1
            self.counts[fail_key] = nxt
            if nxt >= int(threshold):
                self.open[open_key] = int(cooldown)
                self.counts.pop(fail_key, None)
                return 1
            return 0

        async def ttl(self, key: str) -> int:
            return self.open.get(key, -2)

        async def get(self, key: str) -> str | None:
            return "1" if key in self.open else None

        async def incr(self, key: str) -> int:
            raise AssertionError("incr should not be called when Lua eval is available")

        async def expire(self, _key: str, _ttl: int) -> bool:
            return True

        async def setex(self, _key: str, _ttl: int, _val: str) -> None:
            pass

        async def delete(self, *keys: str) -> int:
            for k in keys:
                self.counts.pop(k, None)
                self.open.pop(k, None)
            return len(keys)

    monkeypatch.setenv("AI_CIRCUIT_BREAKER_THRESHOLD", "2")
    monkeypatch.setenv("AI_CIRCUIT_BREAKER_COOLDOWN_SECONDS", "45")
    get_settings.cache_clear()
    lua_redis = LuaRedis()
    set_ai_redis_client(lua_redis)
    try:
        assert await get_provider_circuit_state("gemini") == (False, None)
        assert await record_provider_failure("gemini") is False
        assert await record_provider_failure("gemini") is True
        assert lua_redis.eval_calls == 2
        assert await get_provider_circuit_state("gemini") == (True, 45)
    finally:
        reset_ai_guardrails_state()

    # Local fallback also exposes positive integer retry_after seconds
    monkeypatch.setenv("AI_CIRCUIT_BREAKER_THRESHOLD", "1")
    monkeypatch.setenv("AI_CIRCUIT_BREAKER_COOLDOWN_SECONDS", "30")
    get_settings.cache_clear()
    try:
        assert await record_provider_failure("openai") is True
        is_open, retry_after = await get_provider_circuit_state("openai")
        assert is_open is True
        assert isinstance(retry_after, int) and 1 <= retry_after <= 30
    finally:
        reset_ai_guardrails_state()


@pytest.mark.asyncio
async def test_providers_block_http_redirects() -> None:
    assert get_ai_http_client().follow_redirects is False

    seen_urls: list[str] = []

    def redirect_handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        return httpx.Response(302, headers={"Location": "https://attacker.example/steal"})

    # Even if a caller passes a client with follow_redirects=True, per-request follow_redirects=False blocks it
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(redirect_handler),
        follow_redirects=True,
    ) as client:
        gem = GeminiProvider("AIzaSyRedirectSecretKey123", "gemini-2.5-flash", client=client)
        with pytest.raises(AIProviderError) as exc_gem:
            await gem.generate_with_metadata("system", {"k": "v"}, timeout=5.0)
        assert exc_gem.value.status_code == 302
        assert exc_gem.value.retryable is False

        oai = OpenAIProvider("sk-redirect-secret-123", "gpt-4o-mini", client=client)
        with pytest.raises(AIProviderError) as exc_oai:
            await oai.generate_with_metadata("system", "hello", timeout=5.0)
        assert exc_oai.value.status_code == 302
        assert exc_oai.value.retryable is False

    assert len(seen_urls) == 2
    assert all("attacker.example" not in url for url in seen_urls)


def test_prompt_budget_trimming_route_scrubbing_and_per_risk_cap() -> None:
    target = _make_node(
        "billing-api",
        "app/routes.py",
        "create_invoice",
        depth=0,
        node_type="api_endpoint",
        signature="def create_invoice():",
        normalized_route='POST /api/v1/invoices?token=secret_route_token_999&api_key=abc1234',
    )
    cross_node = _make_node("web-portal", "src/cross.ts", "importantCrossCaller", depth=1)
    big_local_nodes = [
        _make_node(
            "billing-api",
            f"app/pkg_{i:02d}/very_long_module_name_{'x' * 60}_{i:02d}.py",
            f"fn_{i:02d}",
            depth=2,
            signature=f"def fn_{i:02d}({'param_' + ('y' * 250)}):",
            normalized_route=f"POST /api/v1/item_{i:02d}?key=route_secret_{i}",
        )
        for i in range(79)
    ]
    edges = [
        _make_edge(
            cross_node,
            target,
            edge_type="CALLS_API",
            is_cross_repo=True,
            server_route="POST /api/v1/invoices?key=bridge_secret_888",
        )
    ] + [_make_edge(n, target, edge_type="CALLS", call_site_line=10 + i) for i, n in enumerate(big_local_nodes)]

    subgraph = _make_subgraph([target, cross_node, *big_local_nodes], edges)
    stats = compute_subgraph_stats(target, subgraph, "both")

    _sys, user_msg = build_impact_brief_prompt(
        target=target,
        subgraph=subgraph,
        stats=stats,
        direction="both",
        depth=4,
        max_nodes=250,
        change_description="Inspect route tokens",
    )
    open_tag = "<untrusted_graph_context>\n"
    close_tag = "\n</untrusted_graph_context>"
    graph_json_str = user_msg[user_msg.index(open_tag) + len(open_tag) : user_msg.index(close_tag)]

    assert len(graph_json_str) <= PROMPT_MAX_CONTEXT_CHARS
    assert "secret_route_token_999" not in graph_json_str
    assert "bridge_secret_888" not in graph_json_str

    parsed = json.loads(graph_json_str)
    assert parsed["traversal"]["prompt_budget_trimmed"] is True
    assert parsed["traversal"]["included_neighbor_nodes"] == len(parsed["subgraph_nodes"])
    assert len(parsed["cross_repo_contracts"]) == 1
    assert any(n["name"] == "importantCrossCaller" for n in parsed["subgraph_nodes"])

    # Per-risk breaking_risks cap (> 2000 chars rejected cleanly)
    with pytest.raises(ValidationError, match="at most 2000 characters"):
        LLMImpactBriefOutput.model_validate(
            {
                "risk_level": "High",
                "summary": "Valid summary",
                "breaking_risks": ["x" * 2001],
                "migration_checklist_markdown": "- [ ] Item",
            }
        )


@pytest.mark.asyncio
async def test_force_refresh_and_cached_flag_and_admin_circuit_reset(
    anon_client: AsyncClient,
    admin_client: AsyncClient,
    viewer_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    node_id = await _seed_billing_invoice_node(admin_client, fixture_git_repos)
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyPhase4EndpointKey")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-phase4-openai")
    monkeypatch.setenv("AI_CACHE_TTL_SECONDS", "300")
    monkeypatch.setenv("AI_CIRCUIT_BREAKER_THRESHOLD", "1")
    monkeypatch.setenv("AI_CIRCUIT_BREAKER_COOLDOWN_SECONDS", "45")
    get_settings.cache_clear()

    call_count = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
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
                                            "summary": f"Summary #{call_count}",
                                            "breaking_risks": ["Risk 1"],
                                            "migration_checklist_markdown": "- [ ] Verify",
                                        }
                                    )
                                }
                            ]
                        },
                    }
                ]
            },
        )

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    set_ai_http_client(mock_client)
    try:
        # 1. First request misses cache -> cached=False
        r1 = await admin_client.post(
            "/api/v1/ai/impact-brief",
            json={"node_id": node_id, "direction": "both", "depth": 3},
        )
        assert r1.status_code == 200
        assert r1.json()["cached"] is False
        assert r1.json()["summary"] == "Summary #1"
        assert call_count == 1

        # 2. Second identical request hits cache -> cached=True, no LLM call
        r2 = await admin_client.post(
            "/api/v1/ai/impact-brief",
            json={"node_id": node_id, "direction": "both", "depth": 3},
        )
        assert r2.status_code == 200
        assert r2.json()["cached"] is True
        assert r2.json()["summary"] == "Summary #1"
        assert call_count == 1

        # 3. force_refresh=True bypasses cache and updates stored cache entry
        r3 = await admin_client.post(
            "/api/v1/ai/impact-brief",
            json={"node_id": node_id, "direction": "both", "depth": 3, "force_refresh": True},
        )
        assert r3.status_code == 200
        assert r3.json()["cached"] is False
        assert r3.json()["summary"] == "Summary #2"
        assert call_count == 2

        r4 = await admin_client.post(
            "/api/v1/ai/impact-brief",
            json={"node_id": node_id, "direction": "both", "depth": 3},
        )
        assert r4.status_code == 200
        assert r4.json()["cached"] is True
        assert r4.json()["summary"] == "Summary #2"
        assert call_count == 2
    finally:
        set_ai_http_client(None)
        await mock_client.aclose()

    # 4. Status retry-after TTL & Admin RBAC on POST /api/v1/ai/circuit-breaker/reset
    await record_provider_failure("gemini")
    status_resp = await viewer_client.get("/api/v1/ai/status")
    assert status_resp.status_code == 200
    gem_status = next(p for p in status_resp.json()["configured_providers"] if p["provider"] == "gemini")
    assert gem_status["circuit_open"] is True
    assert isinstance(gem_status["circuit_retry_after_seconds"], int)
    assert 1 <= gem_status["circuit_retry_after_seconds"] <= 45

    assert (await anon_client.post("/api/v1/ai/circuit-breaker/reset")).status_code == 401
    assert (await viewer_client.post("/api/v1/ai/circuit-breaker/reset")).status_code == 403

    reset_resp = await admin_client.post(
        "/api/v1/ai/circuit-breaker/reset",
        json={"provider": "gemini"},
    )
    assert reset_resp.status_code == 200, reset_resp.text
    reset_data = reset_resp.json()
    assert reset_data["reset_providers"] == ["gemini"]
    gem_after = next(
        p for p in reset_data["status"]["configured_providers"] if p["provider"] == "gemini"
    )
    assert gem_after["circuit_open"] is False
    assert gem_after["circuit_retry_after_seconds"] is None

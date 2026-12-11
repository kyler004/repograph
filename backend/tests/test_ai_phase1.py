from __future__ import annotations

import asyncio
import json
import logging
import uuid
from pathlib import Path

import httpx
import pytest
from httpx import AsyncClient
from pydantic import ValidationError
from sqlalchemy import update

from app.core.config import Settings, get_settings, validate_ai_model_name
from app.core.crypto import redact_secret_text
from app.core.database import SyncSessionLocal, async_engine
from app.models.repository import Repository
from app.schemas.ai import LLMImpactBriefOutput
from app.services import impact_brief_service
from app.services.ai.guardrails import (
    reset_ai_guardrails_state,
    set_ai_redis_client,
)
from app.services.ai.heuristic import (
    build_heuristic_brief,
    compute_risk_level,
    compute_subgraph_stats,
)
from app.services.ai.providers import (
    AIProviderError,
    GeminiProvider,
    OpenAIProvider,
    build_provider_chain,
    set_ai_http_client,
)
from app.services.impact_brief_service import clear_spec_cache


def test_redact_secret_text_scrubs_ai_headers_query_params_and_raw_keys() -> None:
    gemini_key = "AIzaSyTestSecretKey_12345"
    openai_key = "sk-test-secret-openai-999"

    sample = (
        f"POST https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
        f"?key={gemini_key}&alt=json failed; "
        f"headers={{'x-goog-api-key: {gemini_key}', 'x-api-key: another_secret_val'}} "
        f"Authorization: Bearer {openai_key} "
        f"fallback=https://example.com?foo=1&api_key=abc123&token=tok_987"
    )
    redacted = redact_secret_text(sample, [gemini_key, openai_key])

    assert gemini_key not in redacted
    assert openai_key not in redacted
    assert "another_secret_val" not in redacted
    assert "abc123" not in redacted
    assert "tok_987" not in redacted
    assert "?key=***REDACTED***&alt=json" in redacted
    assert "&api_key=***REDACTED***&token=***REDACTED***" in redacted
    assert "x-goog-api-key: ***REDACTED***" in redacted
    assert "x-api-key: ***REDACTED***" in redacted
    assert "Authorization: Bearer ***REDACTED***" in redacted


def test_validate_ai_model_name_accepts_safe_names_and_rejects_injection() -> None:
    assert validate_ai_model_name("gemini-2.5-flash") == "gemini-2.5-flash"
    assert validate_ai_model_name("  gpt-4o-mini  ") == "gpt-4o-mini"
    assert validate_ai_model_name("models_v1.2") == "models_v1.2"

    for invalid in (
        None,
        123,
        [],
        "",
        "   ",
        "../foo",
        "a..b",
        "gemini?key=x",
        "foo/bar",
        "a b",
        ".hidden",
        "m" * 129,
    ):
        with pytest.raises(ValueError, match="Invalid AI"):
            validate_ai_model_name(invalid)


def test_settings_ai_defaults_normalization_and_bounds() -> None:
    defaults = Settings(_env_file=None)
    assert defaults.AI_PROVIDER == "auto"
    assert defaults.GEMINI_MODEL is None
    assert defaults.OPENAI_MODEL == "gpt-4o-mini"
    assert defaults.AI_TIMEOUT_SECONDS == 20.0
    assert defaults.AI_MAX_CONCURRENT_REQUESTS == 10
    assert defaults.AI_RATE_LIMIT_PER_MINUTE == 20
    assert defaults.AI_CACHE_TTL_SECONDS == 900

    normalized = Settings(
        _env_file=None,
        AI_PROVIDER="  GEMINI ",
        GEMINI_MODEL="   ",
        OPENAI_MODEL="",
    )
    assert normalized.AI_PROVIDER == "gemini"
    assert normalized.GEMINI_MODEL is None
    assert normalized.OPENAI_MODEL == "gpt-4o-mini"

    empty_provider = Settings(_env_file=None, AI_PROVIDER="")
    assert empty_provider.AI_PROVIDER == "auto"

    with pytest.raises(ValidationError):
        Settings(_env_file=None, AI_PROVIDER="anthropic")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, GEMINI_MODEL="gemini-2.5-flash?key=bad")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, OPENAI_MODEL="../evil")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, AI_TIMEOUT_SECONDS=0.5)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, AI_MAX_CONCURRENT_REQUESTS=0)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, AI_RATE_LIMIT_PER_MINUTE=0)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, AI_CACHE_TTL_SECONDS=-1)


def test_llm_impact_brief_output_strict_validation() -> None:
    valid = LLMImpactBriefOutput.model_validate(
        {
            "risk_level": "High",
            "summary": "  Modifies cross-repo contract.  ",
            "breaking_risks": ["  Signature changed  ", "   "],
            "migration_checklist_markdown": "- [ ] Update caller",
            "unexpected_extra": "ignored",
        }
    )
    assert valid.risk_level == "High"
    assert valid.summary == "Modifies cross-repo contract."
    assert valid.breaking_risks == ["Signature changed"]
    assert valid.migration_checklist_markdown == "- [ ] Update caller"

    empty_risks = LLMImpactBriefOutput.model_validate(
        {
            "risk_level": "Low",
            "summary": "No breaking changes.",
            "breaking_risks": [],
            "migration_checklist_markdown": "- [ ] Run unit tests",
        }
    )
    assert empty_risks.breaking_risks == []

    for bad_payload in (
        {
            "risk_level": "Low",
            "summary": "Ok",
            "breaking_risks": "single string not a list",
            "migration_checklist_markdown": "- [ ] Test",
        },
        {
            "risk_level": "Low",
            "summary": "Ok",
            "breaking_risks": None,
            "migration_checklist_markdown": "- [ ] Test",
        },
        {
            "risk_level": "Low",
            "summary": "Ok",
            "breaking_risks": [{"risk": "nested dict"}],
            "migration_checklist_markdown": "- [ ] Test",
        },
        {
            "risk_level": "Extreme",
            "summary": "Ok",
            "breaking_risks": [],
            "migration_checklist_markdown": "- [ ] Test",
        },
        {
            "risk_level": "Low",
            "summary": "   ",
            "breaking_risks": [],
            "migration_checklist_markdown": "- [ ] Test",
        },
        {
            "risk_level": "Low",
            "summary": "Ok",
            "breaking_risks": [],
            "migration_checklist_markdown": "   ",
        },
    ):
        with pytest.raises(ValidationError):
            LLMImpactBriefOutput.model_validate(bad_payload)


def _make_node(
    repo_name: str,
    file_path: str,
    name: str,
    *,
    depth: int = 1,
    node_type: str = "function",
    start_line: int = 10,
    normalized_route: str | None = None,
) -> dict:
    return {
        "id": uuid.uuid4(),
        "repo_id": uuid.uuid4(),
        "repo_name": repo_name,
        "node_type": node_type,
        "name": name,
        "qualified_name": f"{repo_name}:{file_path}:{name}",
        "file_path": file_path,
        "language": "python",
        "start_line": start_line,
        "end_line": start_line + 10,
        "signature": f"def {name}():",
        "normalized_route": normalized_route,
        "depth": depth,
        "metadata": {},
    }


def _make_edge(
    source_node: dict,
    target_node: dict,
    *,
    edge_type: str = "CALLS",
    is_cross_repo: bool = False,
    call_site_line: int = 42,
    server_route: str | None = None,
) -> dict:
    return {
        "id": uuid.uuid4(),
        "source_node_id": source_node["id"],
        "target_node_id": target_node["id"],
        "edge_type": edge_type,
        "is_cross_repo": is_cross_repo,
        "call_site_line": call_site_line,
        "confidence": 1.0,
        "metadata": {"server_route": server_route} if server_route else {},
    }


def _make_subgraph(nodes: list[dict], edges: list[dict]) -> dict:
    return {
        "nodes": nodes,
        "edges": edges,
        "metrics": {
            "total_nodes": len(nodes),
            "total_edges": len(edges),
            "impacted_repos": sorted({n["repo_name"] for n in nodes}),
            "cross_repo_edges": sum(1 for e in edges if e["is_cross_repo"]),
            "max_hop_reached": max((n["depth"] for n in nodes), default=0),
            "query_time_ms": 1.0,
            "truncated": False,
        },
    }


def test_heuristic_risk_rubric_boundaries() -> None:
    target = _make_node("billing-api", "app/services.py", "target_fn", depth=0)

    # Low: 0 neighbors
    stats_0 = compute_subgraph_stats(target, _make_subgraph([target], []), "both")
    assert compute_risk_level(target, stats_0) == "Low"

    # Low: 1 neighbor in a different file (regression test for old `or len(files) >= 2` bug)
    n1 = _make_node("billing-api", "app/other.py", "caller_1", depth=1)
    stats_1 = compute_subgraph_stats(
        target, _make_subgraph([target, n1], [_make_edge(n1, target)]), "upstream"
    )
    assert stats_1.affected_file_count == 2
    assert compute_risk_level(target, stats_1) == "Low"

    # Low: 2 local neighbors
    n2 = _make_node("billing-api", "app/other.py", "caller_2", depth=1)
    stats_2 = compute_subgraph_stats(
        target,
        _make_subgraph([target, n1, n2], [_make_edge(n1, target), _make_edge(n2, target)]),
        "upstream",
    )
    assert compute_risk_level(target, stats_2) == "Low"

    # Medium: 3 local neighbors across 2 files
    n3 = _make_node("billing-api", "app/other.py", "caller_3", depth=1)
    stats_3 = compute_subgraph_stats(
        target, _make_subgraph([target, n1, n2, n3], []), "upstream"
    )
    assert compute_risk_level(target, stats_3) == "Medium"

    # Medium: 8 local neighbors in only 2 files (requires >= 3 files for High)
    eight_in_two_files = [target] + [
        _make_node("billing-api", "app/other.py", f"c_{i}", depth=1) for i in range(8)
    ]
    stats_8_two_files = compute_subgraph_stats(
        target, _make_subgraph(eight_in_two_files, []), "upstream"
    )
    assert stats_8_two_files.affected_file_count == 2
    assert compute_risk_level(target, stats_8_two_files) == "Medium"

    # High: 8 local neighbors across 3 files
    eight_in_three_files = [target] + [
        _make_node("billing-api", f"app/file_{i % 2}.py", f"c_{i}", depth=1) for i in range(8)
    ]
    stats_8_three_files = compute_subgraph_stats(
        target, _make_subgraph(eight_in_three_files, []), "upstream"
    )
    assert stats_8_three_files.affected_file_count == 3
    assert compute_risk_level(target, stats_8_three_files) == "High"

    # High (NOT Critical!): 15 single-repo neighbors across 4 files
    fifteen_single_repo = [target] + [
        _make_node("billing-api", f"app/f_{i % 3}.py", f"c_{i}", depth=1) for i in range(15)
    ]
    stats_15_single = compute_subgraph_stats(
        target, _make_subgraph(fifteen_single_repo, []), "upstream"
    )
    assert stats_15_single.total_impacted_nodes == 15
    assert compute_risk_level(target, stats_15_single) == "High"

    # High: 1 cross-repo edge
    ext_1 = _make_node("web-portal", "src/api.ts", "callApi", depth=1)
    stats_cross_1 = compute_subgraph_stats(
        target,
        _make_subgraph(
            [target, ext_1],
            [_make_edge(ext_1, target, edge_type="CALLS_API", is_cross_repo=True)],
        ),
        "upstream",
    )
    assert compute_risk_level(target, stats_cross_1) == "High"

    # Critical: 2 cross-repo edges across 2 repos
    ext_2 = _make_node("web-portal", "src/other.ts", "callApi2", depth=1)
    stats_cross_2 = compute_subgraph_stats(
        target,
        _make_subgraph(
            [target, ext_1, ext_2],
            [
                _make_edge(ext_1, target, edge_type="CALLS_API", is_cross_repo=True),
                _make_edge(ext_2, target, edge_type="CALLS_API", is_cross_repo=True),
            ],
        ),
        "upstream",
    )
    assert compute_risk_level(target, stats_cross_2) == "Critical"

    # Critical: 15 neighbors across 2 repos (even with 1 cross-repo edge)
    fifteen_multi_repo = [target, ext_1] + [
        _make_node("billing-api", f"app/f_{i % 3}.py", f"c_{i}", depth=2) for i in range(14)
    ]
    stats_15_multi = compute_subgraph_stats(
        target,
        _make_subgraph(
            fifteen_multi_repo,
            [_make_edge(ext_1, target, edge_type="CALLS_API", is_cross_repo=True)],
        ),
        "upstream",
    )
    assert stats_15_multi.total_impacted_nodes == 15
    assert compute_risk_level(target, stats_15_multi) == "Critical"


def test_heuristic_stats_file_dedup_direction_and_checklist_dedup() -> None:
    # Shared relative path `app/main.py` across two repos must count as 2 distinct files
    target = _make_node(
        "billing-api",
        "app/main.py",
        "create_invoice",
        depth=0,
        node_type="api_endpoint",
        normalized_route="POST /api/v1/invoices",
    )
    caller_a = _make_node("web-portal", "app/main.py", "submitInvoice", depth=1, start_line=25)
    caller_b = _make_node("mobile-app", "src/client.ts", "payNow", depth=1, start_line=12)
    callee_a = _make_node("billing-api", "app/db.py", "insert_row", depth=1, start_line=80)

    edge_b = _make_edge(
        caller_b,
        target,
        edge_type="CALLS_API",
        is_cross_repo=True,
        call_site_line=15,
        server_route="POST /api/v1/invoices",
    )
    edge_a = _make_edge(
        caller_a,
        target,
        edge_type="CALLS_API",
        is_cross_repo=True,
        call_site_line=30,
        server_route="POST /api/v1/invoices",
    )
    edge_down = _make_edge(target, callee_a, edge_type="CALLS", is_cross_repo=False, call_site_line=55)

    # Direction downstream => direct_callers must be 0 for all impacted repos
    downstream_sub = _make_subgraph([target, callee_a], [edge_down])
    down_stats = compute_subgraph_stats(target, downstream_sub, "downstream")
    assert down_stats.impacted_repositories[0].direct_callers == 0

    # Direction both => accurate direct_callers per repo and unique (repo, file) count
    sub_order_1 = _make_subgraph([target, caller_a, caller_b, callee_a], [edge_b, edge_a, edge_down])
    sub_order_2 = _make_subgraph([target, callee_a, caller_b, caller_a], [edge_down, edge_a, edge_b])

    stats_1 = compute_subgraph_stats(target, sub_order_1, "both")
    stats_2 = compute_subgraph_stats(target, sub_order_2, "both")

    assert stats_1.affected_file_count == 4
    assert [r.model_dump() for r in stats_1.impacted_repositories] == [
        {"repo_name": "billing-api", "affected_nodes": 1, "affected_files": 1, "direct_callers": 0},
        {"repo_name": "mobile-app", "affected_nodes": 1, "affected_files": 1, "direct_callers": 1},
        {"repo_name": "web-portal", "affected_nodes": 1, "affected_files": 1, "direct_callers": 1},
    ]

    # Deterministic ordering regardless of input nodes/edges order
    brief_1 = build_heuristic_brief(target, sub_order_1, stats_1, "Add currency field")
    brief_2 = build_heuristic_brief(target, sub_order_2, stats_2, "Add currency field")
    assert brief_1.model_dump() == brief_2.model_dump()
    assert brief_1.risk_level == "Critical"
    assert brief_1.source_mode == "heuristic"

    # Cross-repo consumers appear as Cross-Repo Consumer and must NOT be duplicated in Hop 1 lines
    checklist = brief_1.migration_checklist_markdown
    assert checklist.count("submitInvoice") == 1
    assert checklist.count("payNow") == 1
    assert "Cross-Repo Consumer (mobile-app)" in checklist
    assert "Cross-Repo Consumer (web-portal)" in checklist
    assert "Hop 1 (billing-api)" in checklist
    assert checklist.index("mobile-app") < checklist.index("web-portal")


async def _seed_billing_invoice_node(
    admin_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
) -> tuple[str, str]:
    repo_resp = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "billing-api",
            "git_url": fixture_git_repos["billing_api"].as_uri(),
            "default_branch": "main",
        },
    )
    assert repo_resp.status_code == 201, repo_resp.text
    search_resp = await admin_client.get("/api/v1/symbols/search", params={"q": "create_invoice"})
    assert search_resp.status_code == 200
    node_id = next(n["id"] for n in search_resp.json() if n["name"] == "create_invoice")
    return repo_resp.json()["id"], node_id


@pytest.mark.asyncio
async def test_gemini_provider_uses_header_auth_schema_and_redacts_errors(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret_key = "AIzaSyGeminiSuperSecretToken98765"
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["params"] = dict(request.url.params)
        captured["headers"] = {k.lower(): v for k, v in request.headers.items()}
        captured["body"] = json.loads(request.content.decode("utf-8"))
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
                                            "summary": "Changes create_invoice endpoint.",
                                            "breaking_risks": [],
                                            "migration_checklist_markdown": "- [ ] Verify callers",
                                        }
                                    )
                                }
                            ]
                        },
                    }
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = GeminiProvider(secret_key, "gemini-2.5-flash", client=client)
        out = await provider.generate("system", {"target": "x"}, timeout=5.0)

    assert out.risk_level == "High"
    assert out.breaking_risks == []
    assert "key" not in captured["params"]
    assert captured["headers"].get("x-goog-api-key") == secret_key
    gen_cfg = captured["body"]["generationConfig"]
    assert gen_cfg["responseMimeType"] == "application/json"
    assert "responseSchema" in gen_cfg
    assert "additionalProperties" not in json.dumps(gen_cfg["responseSchema"])

    # Verify HTTP 429 error redacts secret key completely
    def error_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": f"rate limited for {secret_key}"}})

    caplog.set_level(logging.WARNING)
    async with httpx.AsyncClient(transport=httpx.MockTransport(error_handler)) as client:
        provider = GeminiProvider(secret_key, "gemini-2.5-flash", client=client)
        with pytest.raises(AIProviderError) as exc_info:
            await provider.generate("system", {"target": "x"}, timeout=5.0)
    assert exc_info.value.status_code == 429
    assert secret_key not in exc_info.value.reason
    assert secret_key not in caplog.text


@pytest.mark.asyncio
async def test_openai_provider_uses_configured_model_json_schema_and_redacts_401() -> None:
    secret_key = "sk-openai-super-secret-token-4321"
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["headers"] = {k.lower(): v for k, v in request.headers.items()}
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps(
                                {
                                    "risk_level": "Medium",
                                    "summary": "OpenAI analysis complete.",
                                    "breaking_risks": ["Schema field updated"],
                                    "migration_checklist_markdown": "- [ ] Check OpenAI item",
                                }
                            )
                        },
                    }
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OpenAIProvider(secret_key, "gpt-4.1-mini", client=client)
        out = await provider.generate("system", {"target": "x"}, timeout=5.0)

    assert out.risk_level == "Medium"
    assert captured["headers"].get("authorization") == f"Bearer {secret_key}"
    assert captured["body"]["model"] == "gpt-4.1-mini"
    rf = captured["body"]["response_format"]
    assert rf["type"] == "json_schema"
    assert rf["json_schema"]["strict"] is True
    assert rf["json_schema"]["schema"]["additionalProperties"] is False

    def err_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": f"Invalid key {secret_key}"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(err_handler)) as client:
        provider = OpenAIProvider(secret_key, "gpt-4.1-mini", client=client)
        with pytest.raises(AIProviderError) as exc_info:
            await provider.generate("system", {"target": "x"}, timeout=5.0)
    assert exc_info.value.status_code == 401
    assert secret_key not in exc_info.value.reason


def test_build_provider_chain_rejects_malicious_spec_model() -> None:
    settings = Settings(_env_file=None, GEMINI_API_KEY="AIzaSyFakeKey", AI_PROVIDER="gemini")
    chain = build_provider_chain(settings, {"model": "../../v1/other?x=1"})
    assert len(chain) == 1
    assert chain[0].model == "gemini-2.5-flash"

    chain_none = build_provider_chain(settings, {"model": None})
    assert len(chain_none) == 1
    assert chain_none[0].model == "gemini-2.5-flash"


@pytest.mark.asyncio
async def test_impact_brief_endpoint_failover_empty_risks_and_atomic_fallback(
    admin_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _repo_id, node_id = await _seed_billing_invoice_node(admin_client, fixture_git_repos)

    gemini_key = "AIzaSyEndpointSecretKey111"
    openai_key = "sk-endpoint-openai-secret-222"
    monkeypatch.setenv("GEMINI_API_KEY", gemini_key)
    monkeypatch.setenv("OPENAI_API_KEY", openai_key)
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4o-mini")
    get_settings.cache_clear()

    # 1. Gemini 429 fails over cleanly to OpenAI; empty breaking_risks=[] is preserved (not overwritten!)
    def failover_handler(request: httpx.Request) -> httpx.Response:
        if "generativelanguage.googleapis.com" in str(request.url):
            return httpx.Response(429, json={"error": "quota exceeded"})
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
                                    "summary": "OpenAI failover summary.",
                                    "breaking_risks": [],
                                    "migration_checklist_markdown": "- [ ] OpenAI failover checklist",
                                }
                            )
                        },
                    }
                ]
            },
        )

    caplog.set_level(logging.WARNING)
    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(failover_handler))
    set_ai_http_client(mock_client)
    try:
        resp = await admin_client.post(
            "/api/v1/ai/impact-brief",
            json={"node_id": node_id, "direction": "both", "depth": 3},
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["source_mode"] == "llm"
        assert body["risk_level"] == "Low"
        assert body["summary"] == "OpenAI failover summary."
        assert body["breaking_risks"] == []
        assert body["migration_checklist_markdown"] == "- [ ] OpenAI failover checklist"
        assert "LLM impact brief generation failed" in caplog.text
        assert gemini_key not in caplog.text
        assert openai_key not in caplog.text
    finally:
        set_ai_http_client(None)
        await mock_client.aclose()

    # 2. Malformed JSON, wrong field types, invalid risk_level, and Gemini safety block
    #    must NEVER 500 and must fall back atomically to source_mode="heuristic".
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    get_settings.cache_clear()

    bad_responses = [
        {"candidates": [{"content": {"parts": [{"text": "{not-valid-json"}]}}]},
        {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps(
                                    {
                                        "risk_level": "High",
                                        "summary": "Valid summary",
                                        "breaking_risks": "wrong-type-string",
                                        "migration_checklist_markdown": "- [ ] Step 1",
                                    }
                                )
                            }
                        ]
                    }
                }
            ]
        },
        {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps(
                                    {
                                        "risk_level": "Catastrophic",
                                        "summary": "Valid summary",
                                        "breaking_risks": [],
                                        "migration_checklist_markdown": "- [ ] Step 1",
                                    }
                                )
                            }
                        ]
                    }
                }
            ]
        },
        {"candidates": [], "promptFeedback": {"blockReason": "SAFETY"}},
    ]

    for bad_payload in bad_responses:
        mock_bad = httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda _req, p=bad_payload: httpx.Response(200, json=p)
            )
        )
        set_ai_http_client(mock_bad)
        try:
            resp = await admin_client.post(
                "/api/v1/ai/impact-brief",
                json={"node_id": node_id, "direction": "both", "depth": 3},
            )
            assert resp.status_code == 200, resp.text
            data = resp.json()
            assert data["source_mode"] == "heuristic"
            assert "Migration Checklist" in data["migration_checklist_markdown"]
            assert "Valid summary" not in data["summary"]
        finally:
            set_ai_http_client(None)
            await mock_bad.aclose()


@pytest.mark.asyncio
async def test_spec_loader_warns_on_missing_spec_or_bad_model_and_still_serves(
    admin_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _repo_id, node_id = await _seed_billing_invoice_node(admin_client, fixture_git_repos)

    missing_dir = tmp_path / "no_such_antigravity"
    missing_dir.mkdir()
    monkeypatch.setenv("ANTIGRAVITY_DIR", str(missing_dir))
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyFallbackTestKey")
    get_settings.cache_clear()
    clear_spec_cache()

    called_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        called_urls.append(str(request.url))
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "risk_level": "Medium",
                                            "summary": "Fallback spec prompt worked.",
                                            "breaking_risks": ["Risk 1"],
                                            "migration_checklist_markdown": "- [ ] Item",
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )

    caplog.set_level(logging.WARNING)
    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    set_ai_http_client(mock_client)
    try:
        resp = await admin_client.post(
            "/api/v1/ai/impact-brief",
            json={"node_id": node_id, "direction": "both", "depth": 3},
        )
        assert resp.status_code == 200
        assert resp.json()["source_mode"] == "llm"
        assert "Impact analyst spec not found" in caplog.text
        assert any("gemini-2.5-flash:generateContent" in u for u in called_urls)
    finally:
        set_ai_http_client(None)
        await mock_client.aclose()


def _gemini_ok_response(
    summary: str = "LLM summary",
    risk_level: str = "High",
    breaking_risks: list[str] | None = None,
) -> httpx.Response:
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
                                        "risk_level": risk_level,
                                        "summary": summary,
                                        "breaking_risks": (
                                            ["Contract updated"]
                                            if breaking_risks is None
                                            else breaking_risks
                                        ),
                                        "migration_checklist_markdown": "- [ ] Verify callers",
                                    }
                                )
                            }
                        ]
                    },
                }
            ]
        },
    )


@pytest.mark.asyncio
async def test_impact_brief_releases_db_pool_before_llm_call(
    admin_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Note: Do NOT request `async_session` fixture here so no extra connection is open.
    _repo_id, node_id = await _seed_billing_invoice_node(admin_client, fixture_git_repos)
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyPoolCheckKey")
    get_settings.cache_clear()

    observed_checkedout: list[int] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        observed_checkedout.append(async_engine.pool.checkedout())
        return _gemini_ok_response("Pool check OK")

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    set_ai_http_client(mock_client)
    try:
        resp = await admin_client.post(
            "/api/v1/ai/impact-brief",
            json={"node_id": node_id, "direction": "both", "depth": 3},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["source_mode"] == "llm"
        assert observed_checkedout == [0]
        assert async_engine.pool.checkedout() == 0
    finally:
        set_ai_http_client(None)
        await mock_client.aclose()


@pytest.mark.asyncio
async def test_ai_rate_limit_per_user_and_redis_lua_cache(
    admin_client: AsyncClient,
    viewer_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _repo_id, node_id = await _seed_billing_invoice_node(admin_client, fixture_git_repos)
    monkeypatch.setenv("AI_RATE_LIMIT_PER_MINUTE", "2")
    monkeypatch.setenv("AI_CACHE_TTL_SECONDS", "0")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyRateLimitKey")
    get_settings.cache_clear()

    mock_client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _req: _gemini_ok_response("Rate limit test"))
    )
    set_ai_http_client(mock_client)
    try:
        # Viewer: first 2 succeed, 3rd is rate-limited with 429 + Retry-After
        for _ in range(2):
            r_ok = await viewer_client.post(
                "/api/v1/ai/impact-brief",
                json={"node_id": node_id, "direction": "both", "depth": 3},
            )
            assert r_ok.status_code == 200

        r_429 = await viewer_client.post(
            "/api/v1/ai/impact-brief",
            json={"node_id": node_id, "direction": "both", "depth": 3},
        )
        assert r_429.status_code == 429
        assert int(r_429.headers["retry-after"]) >= 1

        # Per-user isolation: admin_client is unaffected by viewer_client's limit
        r_admin = await admin_client.post(
            "/api/v1/ai/impact-brief",
            json={"node_id": node_id, "direction": "both", "depth": 3},
        )
        assert r_admin.status_code == 200
    finally:
        set_ai_http_client(None)
        await mock_client.aclose()

    # Fake async Redis client exercising Lua rate limiter + Redis cache GET/SETEX
    reset_ai_guardrails_state()
    monkeypatch.setenv("AI_CACHE_TTL_SECONDS", "120")
    get_settings.cache_clear()

    class FakeAsyncRedis:
        def __init__(self) -> None:
            self.counts: dict[str, int] = {}
            self.kv: dict[str, tuple[int, str]] = {}
            self.eval_calls = 0
            self.get_calls = 0
            self.setex_calls = 0

        async def eval(self, _script: str, _numkeys: int, key: str, window: int) -> list[int]:
            self.eval_calls += 1
            self.counts[key] = self.counts.get(key, 0) + 1
            return [self.counts[key], int(window)]

        async def get(self, key: str) -> str | None:
            self.get_calls += 1
            item = self.kv.get(key)
            return item[1] if item is not None else None

        async def setex(self, key: str, ttl: int, value: str) -> None:
            self.setex_calls += 1
            self.kv[key] = (ttl, value)

    fake_redis = FakeAsyncRedis()
    set_ai_redis_client(fake_redis)

    llm_calls = 0

    def counting_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal llm_calls
        llm_calls += 1
        return _gemini_ok_response("Cached via Redis")

    mock_client_redis = httpx.AsyncClient(transport=httpx.MockTransport(counting_handler))
    set_ai_http_client(mock_client_redis)
    try:
        r1 = await admin_client.post(
            "/api/v1/ai/impact-brief",
            json={"node_id": node_id, "direction": "both", "depth": 3},
        )
        assert r1.status_code == 200
        assert r1.json()["summary"] == "Cached via Redis"

        r2 = await admin_client.post(
            "/api/v1/ai/impact-brief",
            json={"node_id": node_id, "direction": "both", "depth": 3},
        )
        assert r2.status_code == 200
        assert r2.json()["summary"] == "Cached via Redis"

        # 3rd call hits Redis Lua rate limiter (limit=2)
        r3 = await admin_client.post(
            "/api/v1/ai/impact-brief",
            json={"node_id": node_id, "direction": "both", "depth": 3},
        )
        assert r3.status_code == 429
        assert int(r3.headers["retry-after"]) == 60
        assert llm_calls == 1
        assert fake_redis.eval_calls == 3
        assert fake_redis.get_calls == 2
        assert fake_redis.setex_calls == 1
    finally:
        set_ai_http_client(None)
        set_ai_redis_client(None)
        await mock_client_redis.aclose()


@pytest.mark.asyncio
async def test_ai_concurrency_cap_degrades_gracefully_to_heuristic(
    admin_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _repo_id, node_id = await _seed_billing_invoice_node(admin_client, fixture_git_repos)
    monkeypatch.setenv("AI_MAX_CONCURRENT_REQUESTS", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyConcurrencyKey")
    get_settings.cache_clear()
    monkeypatch.setattr(impact_brief_service, "_LLM_SLOT_WAIT_TIMEOUT", 0.05)

    first_started = asyncio.Event()
    release_first = asyncio.Event()

    async def gated_handler(_request: httpx.Request) -> httpx.Response:
        first_started.set()
        await release_first.wait()
        return _gemini_ok_response("First slow LLM succeeded")

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(gated_handler))
    set_ai_http_client(mock_client)
    try:
        task1 = asyncio.create_task(
            admin_client.post(
                "/api/v1/ai/impact-brief",
                json={
                    "node_id": node_id,
                    "direction": "both",
                    "depth": 3,
                    "change_description": "first",
                },
            )
        )
        await asyncio.wait_for(first_started.wait(), timeout=2.0)

        resp2 = await admin_client.post(
            "/api/v1/ai/impact-brief",
            json={
                "node_id": node_id,
                "direction": "both",
                "depth": 3,
                "change_description": "second",
            },
        )
        assert resp2.status_code == 200
        assert resp2.json()["source_mode"] == "heuristic"

        release_first.set()
        resp1 = await task1
        assert resp1.status_code == 200
        assert resp1.json()["source_mode"] == "llm"
        assert resp1.json()["summary"] == "First slow LLM succeeded"
    finally:
        release_first.set()
        set_ai_http_client(None)
        await mock_client.aclose()


@pytest.mark.asyncio
async def test_ai_response_cache_hit_commit_invalidation_and_never_caches_heuristic(
    admin_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo_id, node_id = await _seed_billing_invoice_node(admin_client, fixture_git_repos)
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyCacheTestKey")
    monkeypatch.setenv("AI_CACHE_TTL_SECONDS", "300")
    get_settings.cache_clear()

    mode = {"fail": True}
    call_count = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        if mode["fail"]:
            return httpx.Response(500, json={"error": "temporary outage"})
        return _gemini_ok_response(f"LLM summary call #{call_count}")

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    set_ai_http_client(mock_client)
    try:
        # 1. Transient failure returns heuristic and MUST NOT be cached
        r_fail = await admin_client.post(
            "/api/v1/ai/impact-brief",
            json={"node_id": node_id, "direction": "both", "depth": 3},
        )
        assert r_fail.status_code == 200
        assert r_fail.json()["source_mode"] == "heuristic"
        assert call_count == 1

        # 2. Recovery calls LLM and caches response
        mode["fail"] = False
        r_llm1 = await admin_client.post(
            "/api/v1/ai/impact-brief",
            json={"node_id": node_id, "direction": "both", "depth": 3},
        )
        assert r_llm1.status_code == 200
        assert r_llm1.json()["source_mode"] == "llm"
        assert r_llm1.json()["summary"] == "LLM summary call #2"
        assert call_count == 2

        # 3. Identical repeat call hits cache (provider NOT called again)
        r_llm2 = await admin_client.post(
            "/api/v1/ai/impact-brief",
            json={"node_id": node_id, "direction": "both", "depth": 3},
        )
        assert r_llm2.status_code == 200
        assert r_llm2.json()["summary"] == "LLM summary call #2"
        assert call_count == 2

        # 4. Updating last_indexed_commit busts cache
        with SyncSessionLocal() as sync_sess:
            sync_sess.execute(
                update(Repository)
                .where(Repository.id == uuid.UUID(repo_id))
                .values(last_indexed_commit="deadbeef" * 5)
            )
            sync_sess.commit()

        r_llm3 = await admin_client.post(
            "/api/v1/ai/impact-brief",
            json={"node_id": node_id, "direction": "both", "depth": 3},
        )
        assert r_llm3.status_code == 200
        assert r_llm3.json()["source_mode"] == "llm"
        assert r_llm3.json()["summary"] == "LLM summary call #3"
        assert call_count == 3
    finally:
        set_ai_http_client(None)
        await mock_client.aclose()


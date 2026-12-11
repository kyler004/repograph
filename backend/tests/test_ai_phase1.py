from __future__ import annotations

import uuid

import pytest
from pydantic import ValidationError

from app.core.config import Settings, validate_ai_model_name
from app.core.crypto import redact_secret_text
from app.schemas.ai import LLMImpactBriefOutput
from app.services.ai.heuristic import (
    build_heuristic_brief,
    compute_risk_level,
    compute_subgraph_stats,
)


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


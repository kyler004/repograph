from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings, validate_ai_model_name
from app.core.crypto import redact_secret_text
from app.schemas.ai import LLMImpactBriefOutput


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

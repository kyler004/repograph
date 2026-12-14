"""AI impact brief submodules (heuristic scoring, prompts, prompt builder, providers, guardrails)."""

from app.services.ai.guardrails import (
    AIConcurrencyLimitError,
    AIRateLimitExceededError,
    acquire_llm_slot,
    build_brief_cache_key,
    check_ai_rate_limit,
    close_ai_redis_client,
    get_ai_redis_client,
    get_cached_brief,
    reset_ai_guardrails_state,
    set_ai_redis_client,
    set_cached_brief,
)
from app.services.ai.heuristic import (
    SubgraphStats,
    build_heuristic_brief,
    compute_risk_level,
    compute_subgraph_stats,
)
from app.services.ai.prompt_builder import (
    build_impact_brief_prompt,
    escape_delimiter_text,
    sanitize_signature_for_llm,
)
from app.services.ai.prompts import (
    DEFAULT_GEMINI_MODEL,
    IMPACT_ANALYST_SYSTEM_PROMPT,
    PROMPT_VERSION,
    get_impact_analyst_prompt,
)
from app.services.ai.providers import (
    AIProviderError,
    GeminiProvider,
    LLMProvider,
    OpenAIProvider,
    build_provider_chain,
    close_ai_http_client,
    get_ai_http_client,
    set_ai_http_client,
)

__all__ = [
    "AIConcurrencyLimitError",
    "AIProviderError",
    "AIRateLimitExceededError",
    "DEFAULT_GEMINI_MODEL",
    "GeminiProvider",
    "IMPACT_ANALYST_SYSTEM_PROMPT",
    "LLMProvider",
    "OpenAIProvider",
    "PROMPT_VERSION",
    "SubgraphStats",
    "acquire_llm_slot",
    "build_brief_cache_key",
    "build_heuristic_brief",
    "build_impact_brief_prompt",
    "build_provider_chain",
    "check_ai_rate_limit",
    "close_ai_http_client",
    "close_ai_redis_client",
    "compute_risk_level",
    "compute_subgraph_stats",
    "escape_delimiter_text",
    "get_ai_http_client",
    "get_ai_redis_client",
    "get_cached_brief",
    "get_impact_analyst_prompt",
    "reset_ai_guardrails_state",
    "sanitize_signature_for_llm",
    "set_ai_http_client",
    "set_ai_redis_client",
    "set_cached_brief",
]

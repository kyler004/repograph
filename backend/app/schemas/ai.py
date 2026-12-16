from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

RiskLevel = Literal["Low", "Medium", "High", "Critical"]
SourceMode = Literal["llm", "heuristic"]
ProviderName = Literal["gemini", "openai", "heuristic"]
BlastDirection = Literal["upstream", "downstream", "both"]


class ImpactBriefRequest(BaseModel):
    node_id: UUID
    direction: BlastDirection = "both"
    depth: int = Field(default=3, ge=1, le=6)
    max_nodes: int = Field(default=250, ge=1, le=500)
    change_description: str | None = Field(default=None, max_length=1000)
    force_refresh: bool = False


class ImpactedRepoSummary(BaseModel):
    repo_name: str
    affected_nodes: int
    affected_files: int
    direct_callers: int


class ImpactBriefResponse(BaseModel):
    node_id: UUID
    qualified_name: str
    risk_level: RiskLevel
    source_mode: SourceMode
    provider: ProviderName | None = None
    model: str | None = None
    summary: str
    impacted_repositories: list[ImpactedRepoSummary]
    breaking_risks: list[str]
    migration_checklist_markdown: str
    total_impacted_nodes: int
    cross_repo_edges: int
    truncated: bool = False
    cached: bool = False


_MAX_BREAKING_RISK_CHARS = 2000


class LLMImpactBriefOutput(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    risk_level: RiskLevel
    summary: str = Field(min_length=1, max_length=4000)
    breaking_risks: list[str] = Field(default_factory=list, max_length=50)
    migration_checklist_markdown: str = Field(min_length=1, max_length=16000)

    @field_validator("breaking_risks", mode="before")
    @classmethod
    def _validate_breaking_risks(cls, value: Any) -> list[str]:
        if not isinstance(value, list):
            raise ValueError("breaking_risks must be a list of strings")
        cleaned: list[str] = []
        for item in value:
            if not isinstance(item, str):
                raise ValueError("Each breaking_risks item must be a string")
            stripped = item.strip()
            if len(stripped) > _MAX_BREAKING_RISK_CHARS:
                raise ValueError(
                    f"Each breaking_risks item must be at most {_MAX_BREAKING_RISK_CHARS} characters"
                )
            if stripped:
                cleaned.append(stripped)
        return cleaned


class AIProviderStatus(BaseModel):
    provider: Literal["gemini", "openai"]
    model: str
    circuit_open: bool = False
    circuit_retry_after_seconds: int | None = None


class AIStatusResponse(BaseModel):
    mode: Literal["auto", "gemini", "openai", "heuristic"]
    effective_mode: SourceMode
    configured_providers: list[AIProviderStatus]
    fallback_mode: Literal["heuristic"] = "heuristic"
    prompt_version: str
    max_nodes_default: int = 250
    rate_limit_per_minute: int
    max_concurrent_requests: int
    cache_ttl_seconds: int


class AICircuitResetRequest(BaseModel):
    provider: Literal["gemini", "openai"] | None = None


class AICircuitResetResponse(BaseModel):
    reset_providers: list[Literal["gemini", "openai"]]
    status: AIStatusResponse

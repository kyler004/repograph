from uuid import UUID
from pydantic import BaseModel, Field


class ImpactBriefRequest(BaseModel):
    node_id: UUID
    direction: str = Field(default="both", pattern="^(upstream|downstream|both)$")
    depth: int = Field(default=3, ge=1, le=6)
    change_description: str | None = Field(default=None, max_length=1000)


class ImpactedRepoSummary(BaseModel):
    repo_name: str
    affected_nodes: int
    affected_files: int
    direct_callers: int


class ImpactBriefResponse(BaseModel):
    node_id: UUID
    qualified_name: str
    risk_level: str  # Low | Medium | High | Critical
    source_mode: str  # llm | heuristic
    summary: str
    impacted_repositories: list[ImpactedRepoSummary]
    breaking_risks: list[str]
    migration_checklist_markdown: str
    total_impacted_nodes: int
    cross_repo_edges: int

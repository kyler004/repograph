from typing import Any
from uuid import UUID
from pydantic import BaseModel, Field


class GraphNodeOut(BaseModel):
    id: UUID
    repo_id: UUID
    repo_name: str
    node_type: str
    name: str
    qualified_name: str
    file_path: str
    language: str
    start_line: int
    end_line: int
    signature: str | None = None
    normalized_route: str | None = None
    depth: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)


class GraphEdgeOut(BaseModel):
    id: UUID
    source_node_id: UUID
    target_node_id: UUID
    edge_type: str
    is_cross_repo: bool
    call_site_line: int | None = None
    confidence: float = 1.0
    metadata: dict[str, Any] = Field(default_factory=dict)


class BlastRadiusMetrics(BaseModel):
    total_nodes: int
    total_edges: int
    impacted_repos: list[str]
    cross_repo_edges: int
    max_hop_reached: int
    query_time_ms: float
    truncated: bool = False


class BlastRadiusResponse(BaseModel):
    target_node_id: UUID
    direction: str
    depth: int
    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]
    metrics: BlastRadiusMetrics


class ShortestPathResponse(BaseModel):
    source_id: UUID
    target_id: UUID
    found: bool
    hop_count: int
    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]


class OverviewResponse(BaseModel):
    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]
    metrics: BlastRadiusMetrics


class SymbolSearchItem(BaseModel):
    id: UUID
    repo_id: UUID
    repo_name: str
    node_type: str
    name: str
    qualified_name: str
    file_path: str
    language: str
    start_line: int
    end_line: int
    signature: str | None = None
    normalized_route: str | None = None
    score: float = 1.0


class SymbolSourceOut(BaseModel):
    id: UUID
    repo_id: UUID
    repo_name: str
    node_type: str
    name: str
    qualified_name: str
    file_path: str
    language: str
    start_line: int
    end_line: int
    signature: str | None = None
    normalized_route: str | None = None
    context_start_line: int
    context_end_line: int
    total_file_lines: int
    code: str
    caller_count: int
    callee_count: int
    cross_repo_caller_count: int
    cross_repo_callee_count: int
    source_url: str | None = None

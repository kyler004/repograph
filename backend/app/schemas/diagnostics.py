from uuid import UUID
from pydantic import BaseModel


class OrphanEndpointItem(BaseModel):
    id: UUID
    repo_id: UUID
    repo_name: str
    name: str
    qualified_name: str
    file_path: str
    start_line: int
    end_line: int
    normalized_route: str | None = None


class DeadSymbolItem(BaseModel):
    id: UUID
    repo_id: UUID
    repo_name: str
    node_type: str
    name: str
    qualified_name: str
    file_path: str
    start_line: int
    end_line: int


class OrphansResponse(BaseModel):
    orphaned_endpoints: list[OrphanEndpointItem]
    dead_symbols: list[DeadSymbolItem]
    total_orphaned_endpoints: int = 0
    total_dead_symbols: int = 0
    has_more_endpoints: bool = False
    has_more_dead_symbols: bool = False


class CycleNodeItem(BaseModel):
    id: UUID
    repo_id: UUID
    repo_name: str
    name: str
    qualified_name: str
    file_path: str


class CycleItem(BaseModel):
    size: int
    repo_name: str
    nodes: list[CycleNodeItem]


class CyclesResponse(BaseModel):
    cycles: list[CycleItem]
    total_cycles: int = 0
    has_more: bool = False


class BridgeNodeSummary(BaseModel):
    id: UUID
    repo_id: UUID
    repo_name: str
    node_type: str
    name: str
    qualified_name: str
    file_path: str
    start_line: int
    normalized_route: str | None = None


class BridgeItem(BaseModel):
    edge_id: UUID
    edge_type: str
    call_site_line: int | None = None
    confidence: float
    client_route: str | None = None
    server_route: str | None = None
    source: BridgeNodeSummary
    target: BridgeNodeSummary


class BridgesResponse(BaseModel):
    bridges: list[BridgeItem]
    total_bridges: int = 0
    has_more: bool = False

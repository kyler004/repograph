from dataclasses import dataclass, field
from typing import Any


@dataclass
class ParsedNode:
    node_type: str  # file | class | function | component | api_endpoint
    name: str
    qualified_name: str
    file_path: str
    language: str
    start_line: int
    end_line: int
    blob_sha: str
    signature: str | None = None
    normalized_route: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedReference:
    source_qualified_name: str
    ref_type: str  # IMPORT | CALL | INHERIT | HTTP_CALL
    raw_target: str
    call_site_line: int | None = None
    http_method: str | None = None
    normalized_route: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParseResult:
    nodes: list[ParsedNode] = field(default_factory=list)
    references: list[ParsedReference] = field(default_factory=list)

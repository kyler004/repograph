import uuid
from decimal import Decimal
from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class GraphNode(Base):
    __tablename__ = "graph_nodes"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    repo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    node_type: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    qualified_name: Mapped[str] = mapped_column(Text, nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(32), nullable=False)
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    signature: Mapped[str | None] = mapped_column(Text, nullable=True)
    normalized_route: Mapped[str | None] = mapped_column(String(255), nullable=True)
    blob_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    metadata_: Mapped[dict] = mapped_column(
        "metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb"), default=dict
    )

    repository: Mapped["Repository"] = relationship(back_populates="nodes")  # type: ignore[name-defined]

    __table_args__ = (
        UniqueConstraint("repo_id", "qualified_name", name="uq_graph_nodes_repo_qname"),
        Index("idx_nodes_repo_id", "repo_id"),
        Index("idx_nodes_repo_file", "repo_id", "file_path"),
        Index("idx_nodes_type", "node_type"),
        Index(
            "idx_nodes_normalized_route",
            "normalized_route",
            postgresql_where=text("normalized_route IS NOT NULL"),
        ),
        Index(
            "idx_nodes_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
        Index(
            "idx_nodes_qname_trgm",
            "qualified_name",
            postgresql_using="gin",
            postgresql_ops={"qualified_name": "gin_trgm_ops"},
        ),
    )


class GraphEdge(Base):
    __tablename__ = "graph_edges"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("graph_nodes.id", ondelete="CASCADE"), nullable=False
    )
    target_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("graph_nodes.id", ondelete="CASCADE"), nullable=False
    )
    edge_type: Mapped[str] = mapped_column(String(32), nullable=False)
    is_cross_repo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    call_site_line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), nullable=False, default=Decimal("1.00")
    )
    metadata_: Mapped[dict] = mapped_column(
        "metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb"), default=dict
    )

    __table_args__ = (
        UniqueConstraint(
            "source_node_id",
            "target_node_id",
            "edge_type",
            "call_site_line",
            name="uq_graph_edges_src_tgt_type_line",
            postgresql_nulls_not_distinct=True,
        ),
        Index("idx_edges_source", "source_node_id"),
        Index("idx_edges_target", "target_node_id"),
        Index("idx_edges_source_target", "source_node_id", "target_node_id"),
        Index("idx_edges_target_source", "target_node_id", "source_node_id"),
        Index(
            "idx_edges_cross_repo",
            "is_cross_repo",
            postgresql_where=text("is_cross_repo = TRUE"),
        ),
        Index("idx_edges_type", "edge_type"),
    )


class UnresolvedReference(Base):
    __tablename__ = "unresolved_references"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    repo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    source_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("graph_nodes.id", ondelete="CASCADE"), nullable=False
    )
    ref_type: Mapped[str] = mapped_column(String(32), nullable=False)
    raw_target: Mapped[str] = mapped_column(Text, nullable=False)
    http_method: Mapped[str | None] = mapped_column(String(16), nullable=True)
    normalized_route: Mapped[str | None] = mapped_column(String(255), nullable=True)
    call_site_line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    metadata_: Mapped[dict] = mapped_column(
        "metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb"), default=dict
    )

    __table_args__ = (
        Index("idx_unresolved_repo", "repo_id", "ref_type"),
        Index("idx_unresolved_source", "source_node_id"),
        Index(
            "idx_unresolved_http_route",
            "normalized_route",
            postgresql_where=text("ref_type = 'HTTP_CALL'"),
        ),
    )

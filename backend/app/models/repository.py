import uuid
from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.core.database import Base
from app.core.git_url import canonicalize_git_url


class Repository(Base):
    __tablename__ = "repositories"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    git_url: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_git_url: Mapped[str] = mapped_column(String(512), nullable=False)
    default_branch: Mapped[str] = mapped_column(String(100), nullable=False, default="main")
    auth_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    webhook_secret: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_indexed_commit: Mapped[str | None] = mapped_column(String(40), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    node_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    edge_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    endpoint_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    index_runs: Mapped[list["IndexRun"]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )
    nodes: Mapped[list["GraphNode"]] = relationship(  # type: ignore[name-defined]
        back_populates="repository", cascade="all, delete-orphan"
    )
    source_blobs: Mapped[list["SourceBlob"]] = relationship(  # type: ignore[name-defined]
        back_populates="repository", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("canonical_git_url", name="uq_repositories_canonical_git_url"),
    )

    @validates("git_url")
    def _sync_canonical_git_url(self, _key: str, value: str) -> str:
        cleaned = value.strip()
        self.canonical_git_url = canonicalize_git_url(cleaned)
        return cleaned

    @validates("canonical_git_url")
    def _enforce_canonical_git_url(self, _key: str, value: str) -> str:
        if getattr(self, "git_url", None):
            return canonicalize_git_url(self.git_url)
        return value


class IndexRun(Base):
    __tablename__ = "index_runs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    repo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    trigger: Mapped[str] = mapped_column(String(32), nullable=False, default="initial")
    commit_sha: Mapped[str | None] = mapped_column(String(40), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    files_scanned: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_changed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    nodes_upserted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    edges_created: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    repository: Mapped[Repository] = relationship(back_populates="index_runs")

    __table_args__ = (
        Index("idx_index_runs_repo_started", "repo_id", started_at.desc()),
        Index("idx_index_runs_started_at", started_at.desc()),
    )

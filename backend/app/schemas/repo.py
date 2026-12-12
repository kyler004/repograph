from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.git_url import validate_branch_name, validate_git_url_syntax


class RepoCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    git_url: str = Field(min_length=1)
    default_branch: str = Field(default="main", min_length=1, max_length=100)
    auth_token: str | None = Field(default=None)
    webhook_secret: str | None = Field(default=None)

    @field_validator("git_url")
    @classmethod
    def _validate_git_url(cls, value: str) -> str:
        return validate_git_url_syntax(value)

    @field_validator("default_branch")
    @classmethod
    def _validate_default_branch(cls, value: str) -> str:
        return validate_branch_name(value)


class ReindexRequest(BaseModel):
    force_full: bool = False


class RepoOut(BaseModel):
    id: UUID
    name: str
    git_url: str
    default_branch: str
    last_indexed_commit: str | None = None
    status: str
    last_error: str | None = None
    node_count: int = 0
    edge_count: int = 0
    endpoint_count: int = 0
    has_auth_token: bool = False
    has_webhook_secret: bool = False
    created_at: datetime
    updated_at: datetime


class IndexRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    repo_id: UUID
    trigger: str
    commit_sha: str | None = None
    status: str
    files_scanned: int
    files_changed: int
    nodes_upserted: int
    edges_created: int
    error_message: str | None = None
    started_at: datetime
    finished_at: datetime | None = None

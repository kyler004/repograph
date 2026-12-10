"""Add unique canonical_git_url column to repositories.

Revision ID: 0003_canonical_git_url
Revises: 0002_auth_rbac_api_keys
Create Date: 2026-12-10 00:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.core.git_url import canonicalize_git_url

revision: str = "0003_canonical_git_url"
down_revision: Union[str, None] = "0002_auth_rbac_api_keys"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "repositories",
        sa.Column("canonical_git_url", sa.String(length=512), nullable=True),
    )

    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, git_url FROM repositories ORDER BY created_at ASC, id ASC")
    ).all()
    seen: set[str] = set()
    for repo_id, git_url in rows:
        canon = canonicalize_git_url(git_url or "") or f"unknown/{repo_id}"
        if len(canon) > 512:
            canon = canon[:512]
        if canon in seen:
            suffix = f"#{repo_id}"
            canon = f"{canon[: 512 - len(suffix)]}{suffix}"
        seen.add(canon)
        bind.execute(
            sa.text("UPDATE repositories SET canonical_git_url = :canon WHERE id = :id"),
            {"canon": canon, "id": repo_id},
        )

    op.alter_column(
        "repositories",
        "canonical_git_url",
        existing_type=sa.String(length=512),
        nullable=False,
    )
    op.create_unique_constraint(
        "uq_repositories_canonical_git_url",
        "repositories",
        ["canonical_git_url"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_repositories_canonical_git_url",
        "repositories",
        type_="unique",
    )
    op.drop_column("repositories", "canonical_git_url")

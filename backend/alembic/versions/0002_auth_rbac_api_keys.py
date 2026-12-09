"""Add users, refresh_tokens, and api_keys tables for JWT + RBAC + API Key auth.

Revision ID: 0002_auth_rbac_api_keys
Revises: 0001_initial_schema
Create Date: 2026-12-09 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0002_auth_rbac_api_keys"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE users (
            id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            email VARCHAR(255) NOT NULL UNIQUE,
            display_name VARCHAR(120) NOT NULL,
            password_hash TEXT,
            role VARCHAR(32) NOT NULL DEFAULT 'viewer',
            auth_provider VARCHAR(32) NOT NULL DEFAULT 'local',
            provider_subject TEXT,
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT ck_users_role CHECK (role IN ('admin', 'viewer'))
        );
        """
    )

    op.execute(
        """
        CREATE TABLE refresh_tokens (
            id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            family_id UUID NOT NULL,
            token_hash VARCHAR(64) NOT NULL UNIQUE,
            expires_at TIMESTAMPTZ NOT NULL,
            revoked_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX idx_refresh_tokens_user_id ON refresh_tokens(user_id);
        CREATE INDEX idx_refresh_tokens_family_id ON refresh_tokens(family_id);
        CREATE INDEX idx_refresh_tokens_hash ON refresh_tokens(token_hash);
        """
    )

    op.execute(
        """
        CREATE TABLE api_keys (
            id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            name VARCHAR(120) NOT NULL,
            key_prefix VARCHAR(24) NOT NULL,
            key_hash VARCHAR(64) NOT NULL UNIQUE,
            scope_role VARCHAR(32) NOT NULL DEFAULT 'viewer',
            expires_at TIMESTAMPTZ,
            last_used_at TIMESTAMPTZ,
            revoked_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT ck_api_keys_scope_role CHECK (scope_role IN ('admin', 'viewer'))
        );
        CREATE INDEX idx_api_keys_user_id ON api_keys(user_id);
        CREATE INDEX idx_api_keys_hash ON api_keys(key_hash);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS api_keys;")
    op.execute("DROP TABLE IF EXISTS refresh_tokens;")
    op.execute("DROP TABLE IF EXISTS users;")

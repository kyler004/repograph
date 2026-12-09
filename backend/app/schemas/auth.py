from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, Field

UserRole = Literal["admin", "viewer"]

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_email(value: str) -> str:
    cleaned = value.strip().lower()
    if len(cleaned) > 255 or not _EMAIL_RE.match(cleaned):
        raise ValueError("Invalid email address format")
    return cleaned


ValidatedEmail = Annotated[str, AfterValidator(_validate_email)]


class AuthStatusOut(BaseModel):
    setup_required: bool
    allow_self_registration: bool


class SetupAdminRequest(BaseModel):
    email: ValidatedEmail
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: ValidatedEmail
    password: str = Field(min_length=1, max_length=128)


class RegisterRequest(BaseModel):
    email: ValidatedEmail
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    id: UUID
    email: str
    display_name: str
    role: UserRole
    auth_provider: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class UserCreateRequest(BaseModel):
    email: ValidatedEmail
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = "viewer"


class UserUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    role: UserRole | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)


class ApiKeyCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    scope_role: UserRole = "viewer"
    expires_in_days: int | None = Field(default=90, ge=1, le=365)


class ApiKeyOut(BaseModel):
    id: UUID
    user_id: UUID
    name: str
    key_prefix: str
    scope_role: UserRole
    expires_at: datetime | None = None
    last_used_at: datetime | None = None
    revoked_at: datetime | None = None
    created_at: datetime


class ApiKeyCreatedOut(ApiKeyOut):
    api_key: str

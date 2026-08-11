from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=256)


class BootstrapRequest(LoginRequest):
    workspace_name: str = Field(default="My Cortex", min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=16, max_length=4096)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class ActorResponse(BaseModel):
    id: int
    email: str
    workspace_id: int
    workspace_name: str
    role: str

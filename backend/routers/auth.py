from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.database import get_db
from core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    new_refresh_token,
    refresh_token_hash,
    verify_password,
)
from models.identity import AuthSession, Membership, User, Workspace
from schemas.auth import ActorResponse, BootstrapRequest, LoginRequest, RefreshRequest, TokenResponse

router = APIRouter(prefix="/auth")


async def _issue_tokens(db: AsyncSession, user: User, workspace_id: int, role: str) -> TokenResponse:
    access_token, expires_in = create_access_token(user_id=user.id, workspace_id=workspace_id, role=role)
    refresh = new_refresh_token()
    db.add(AuthSession(
        user_id=user.id,
        refresh_token_hash=refresh_token_hash(refresh),
        expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=settings.refresh_token_days),
    ))
    await db.commit()
    return TokenResponse(access_token=access_token, refresh_token=refresh, expires_in=expires_in)


@router.post("/bootstrap", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def bootstrap(body: BootstrapRequest, db: AsyncSession = Depends(get_db)):
    existing = await db.scalar(select(User.id).limit(1))
    if existing is not None:
        raise HTTPException(status_code=409, detail="initial owner already exists")
    user = User(email=str(body.email).lower(), password_hash=hash_password(body.password), is_system=True)
    db.add(user)
    await db.flush()
    workspace = Workspace(name=body.workspace_name, mode="private", owner_id=user.id)
    db.add(workspace)
    await db.flush()
    db.add(Membership(user_id=user.id, workspace_id=workspace.id, role="owner"))
    await db.commit()
    return await _issue_tokens(db, user, workspace.id, "owner")


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).where(User.email == str(body.email).lower()))
    if user is None or user.status != "active" or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="invalid credentials")
    membership = await db.scalar(select(Membership).where(Membership.user_id == user.id).order_by(Membership.id))
    if membership is None:
        raise HTTPException(status_code=403, detail="no workspace membership")
    return await _issue_tokens(db, user, membership.workspace_id, membership.role)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshRequest, db: AsyncSession = Depends(get_db)):
    session = await db.scalar(select(AuthSession).where(AuthSession.refresh_token_hash == refresh_token_hash(body.refresh_token)))
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if session is None or session.revoked_at is not None or session.expires_at <= now:
        raise HTTPException(status_code=401, detail="refresh token expired or revoked")
    session.revoked_at = now
    user = await db.get(User, session.user_id)
    membership = await db.scalar(select(Membership).where(Membership.user_id == session.user_id).order_by(Membership.id))
    if user is None or membership is None:
        raise HTTPException(status_code=401, detail="invalid session")
    return await _issue_tokens(db, user, membership.workspace_id, membership.role)


@router.get("/me", response_model=ActorResponse)
async def me(request: Request, db: AsyncSession = Depends(get_db)):
    actor = getattr(request.state, "actor", None)
    if actor is None:
        raise HTTPException(status_code=401, detail="authentication required")
    workspace = await db.get(Workspace, actor.workspace_id)
    user = await db.get(User, actor.user_id)
    if workspace is None or user is None:
        raise HTTPException(status_code=401, detail="invalid actor")
    return ActorResponse(id=user.id, email=user.email, workspace_id=workspace.id, workspace_name=workspace.name, role=actor.role)

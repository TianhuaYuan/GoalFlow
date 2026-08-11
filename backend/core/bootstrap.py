from __future__ import annotations

from sqlalchemy import select

from core.database import AsyncSessionLocal
from core.security import hash_password
from models.identity import Membership, User, Workspace


async def ensure_local_owner() -> None:
    """Create a non-secret local owner for desktop mode only."""
    async with AsyncSessionLocal() as db:
        existing = await db.scalar(select(User.id).limit(1))
        if existing is not None:
            return
        user = User(email="local@cortex.invalid", password_hash=hash_password("local-only-owner"), is_system=True)
        db.add(user)
        await db.flush()
        workspace = Workspace(name="Local Cortex", mode="desktop", owner_id=user.id)
        db.add(workspace)
        await db.flush()
        db.add(Membership(user_id=user.id, workspace_id=workspace.id, role="owner"))
        await db.commit()

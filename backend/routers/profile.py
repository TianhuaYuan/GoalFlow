"""用户画像（/api/profile）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from schemas.profile import ProfileUpdate
from services.profile import get_or_create_profile

router = APIRouter(prefix="/profile")


@router.get("")
async def get_profile(db: AsyncSession = Depends(get_db)):
    profile = await get_or_create_profile(db)
    return profile.to_dict()


@router.put("")
async def update_profile(body: ProfileUpdate, db: AsyncSession = Depends(get_db)):
    profile = await get_or_create_profile(db)
    updates = body.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(profile, key, value)
    await db.commit()
    await db.refresh(profile)
    return profile.to_dict()

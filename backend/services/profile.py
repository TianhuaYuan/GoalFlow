"""画像存取：单行 profile 的获取/创建。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.profile import Profile


async def get_or_create_profile(db: AsyncSession) -> Profile:
    """取当前 profile，不存在则创建单行记录。"""
    result = await db.execute(select(Profile))
    profile = result.scalars().first()
    if profile is None:
        profile = Profile()
        db.add(profile)
        await db.commit()
        await db.refresh(profile)
    return profile

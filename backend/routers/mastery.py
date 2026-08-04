"""掌握度（/api/mastery）：雷达图数据源。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from models.skill import SkillTopic

router = APIRouter(prefix="/mastery")


@router.get("")
async def list_mastery(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(SkillTopic).order_by(SkillTopic.name))
    return {"topics": [t.to_dict() for t in result.scalars()]}

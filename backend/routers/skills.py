"""能力图谱（/api/skills）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from services.skill_graph import build_graph, seed_from_plans

router = APIRouter(prefix="/skills")


@router.get("/graph")
async def graph(db: AsyncSession = Depends(get_db)):
    """图谱数据（React Flow 节点 + 边）。"""
    return await build_graph(db)


@router.post("/seed")
async def seed(db: AsyncSession = Depends(get_db)):
    """从学习计划播种图谱（阶段 → 主题节点 + prerequisite 边）。"""
    created = await seed_from_plans(db)
    return {"created": created}

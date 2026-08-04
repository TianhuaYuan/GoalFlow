"""能力图谱（/api/skills）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from services.knowledge_map import compute_knowledge_gaps
from services.mri import compute_cross_concept_patterns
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


@router.get("/cognitive-patterns")
async def cognitive_patterns(db: AsyncSession = Depends(get_db)):
    """跨概念认知模式聚类（M5 核心差异化）。

    聚合不同主题中反复出现的同类认知缺口（如多个主题都 boundary_blur），
    输出"模式 → 主题簇 + 证据数"。纯确定性（基于 MRI 已分类的盲区证据，
    不重新调用 LLM）。
    """
    return {"patterns": await compute_cross_concept_patterns(db)}


@router.get("/knowledge-gaps")
async def knowledge_gaps(db: AsyncSession = Depends(get_db)):
    """知识库归图谱 + 画像融合找缺口。

    资料覆盖的能力图谱节点 vs 薄弱主题对比：
      - gaps.covered_low_mastery：知识库已覆盖但掌握度低（执行/内化不足）
      - gaps.uncovered_low_mastery：掌握度低且知识库未覆盖（缺资料）
    """
    return await compute_knowledge_gaps(db)

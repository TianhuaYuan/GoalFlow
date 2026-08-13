"""能力图谱：从 skill_topics + edges 构建节点/边，支持从学习计划自动播种。

图谱数据供前端 @xyflow/react 渲染（React Flow 节点 + 边）。
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.skill import SkillGraphEdge, SkillTopic
from models.target import LearningPlan, PlanStage

logger = logging.getLogger(__name__)


async def build_graph(db: AsyncSession) -> dict:
    """构建图谱数据：节点（主题+掌握度）+ 边（前置关系）。

    节点 id 用 `topic-{id}`；边用主题名引用（skill_topics.name 唯一索引保证无重名，
    前端按 label 匹配节点 id 即可靠）。
    """
    topics = (await db.execute(select(SkillTopic).order_by(SkillTopic.name))).scalars().all()
    edges = (await db.execute(select(SkillGraphEdge))).scalars().all()

    nodes = [
        {
            "id": f"topic-{t.id}",
            "label": t.name,
            "mastery": round(t.current_mastery * 100),
            "status": t.status,
        }
        for t in topics
    ]
    edge_list = [
        {"source": e.source, "target": e.target, "relation": e.relation}
        for e in edges
    ]
    return {"nodes": nodes, "edges": edge_list}


async def seed_from_plans(db: AsyncSession) -> int:
    """从学习计划播种图谱：每阶段建主题节点，阶段顺序建 prerequisite 边。

    Returns: 新建的主题数。
    """
    stages = (
        await db.execute(
            select(PlanStage)
            .join(LearningPlan, PlanStage.plan_id == LearningPlan.id)
            .order_by(LearningPlan.id, PlanStage.order_index)
        )
    ).scalars().all()

    # 阶段标题 → 主题（去重）
    names: list[str] = []
    for s in stages:
        if s.title and s.title not in names:
            names.append(s.title)

    created = 0
    id_by_name: dict[str, int] = {}
    for name in names:
        existing = (await db.execute(select(SkillTopic).where(SkillTopic.name == name))).scalars().first()
        if existing is None:
            topic = SkillTopic(name=name, current_mastery=0.0, status="planned")
            db.add(topic)
            await db.flush()
            id_by_name[name] = topic.id
            created += 1
        else:
            id_by_name[name] = existing.id

    # 相邻阶段 → prerequisite 边（按计划分组）
    plan_stages: dict[int, list[PlanStage]] = {}
    for s in stages:
        plan_stages.setdefault(s.plan_id, []).append(s)
    for plan_id, group in plan_stages.items():
        for i in range(len(group) - 1):
            src, tgt = group[i].title, group[i + 1].title
            exists = (
                await db.execute(
                    select(SkillGraphEdge).where(
                        SkillGraphEdge.source == src, SkillGraphEdge.target == tgt
                    )
                )
            ).scalars().first()
            if exists is None and src in id_by_name and tgt in id_by_name:
                db.add(SkillGraphEdge(source=src, target=tgt, relation="prerequisite"))

    await db.commit()
    return created

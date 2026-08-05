"""Planner Worker — 生成学习计划草稿。

外壳：调用 `plan_generator.generate_plan` 落 draft 版计划（status="draft"），
供 plan_gate 审批节点打断 → 人类在环 approve/reject。审批决策不在此 worker。
"""
from models.target import LearningTarget
from services.agent.workers.base import BaseWorker
from services.plan_generator import generate_plan


class PlannerWorker(BaseWorker):
    role = "planner"
    system_prompt = (
        "你是学习规划师：根据目标拆解成阶段与每日任务，生成可执行的 draft 学习计划。"
        "计划暂不生效，需人类在环审批后才置为 active。"
    )

    async def _execute(self, db, context: dict, events: list[dict]) -> dict:
        target_id = context.get("target_id")
        if not target_id:
            raise ValueError("缺少 context.target_id")
        target = await db.get(LearningTarget, target_id)
        if target is None:
            raise ValueError(f"目标 {target_id} 不存在")

        self._emit(events, f"为目标「{target.title}」生成计划草稿", pct=20)
        plan = await generate_plan(
            db,
            target,
            self.llm_client,
            total_days=context.get("duration_days"),
        )
        self._emit(events, f"计划草稿生成（#{plan.id}，status=draft）", pct=100)
        return {
            "plan_id": plan.id,
            "title": plan.title,
            "status": plan.status,
            "description": plan.description,
        }

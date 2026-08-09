"""Planner Worker — 生成学习计划草稿。

外壳：调用 `plan_generator.generate_plan` 落 draft 版计划（status="draft"），
供 plan_gate 审批节点打断 → 人类在环 approve/reject。审批决策不在此 worker。
"""
from services.agent.actions import PLANNER_ACTION, PLANNER_ACTION_IMPL
from services.agent.workers.base import BaseWorker
from services.agent.idempotency import claim_action, complete_action


class PlannerWorker(BaseWorker):
    role = "planner"
    action = PLANNER_ACTION
    system_prompt = (
        "你是学习规划师：根据目标拆解成阶段与每日任务，生成可执行的 draft 学习计划。"
        "计划暂不生效，需人类在环审批后才置为 active。"
    )

    async def _execute(self, db, context: dict, events: list[dict]) -> dict:
        target_id = context.get("target_id")
        if not target_id:
            raise ValueError("缺少 context.target_id")
        execution = None
        run_id = context.get("_run_id")
        if run_id:
            claimed, execution = await claim_action(
                db,
                run_id=run_id,
                action_name=PLANNER_ACTION.name,
                idempotency_key=PLANNER_ACTION.idempotency_key(run_id, {"target_id": target_id}),
            )
            if not claimed:
                return execution.result or {}

        output = (
            await PLANNER_ACTION_IMPL.execute(
                db,
                context,
                self.llm_client,
                emit=lambda message, pct: self._emit(events, message, pct=pct),
            )
        ).model_dump(mode="json")
        if execution is not None:
            await complete_action(db, execution, output)
        return output

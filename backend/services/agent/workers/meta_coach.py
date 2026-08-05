"""MetaCoach Worker — 学习策略演化（周报复盘核心）。

外壳：调用 `meta_coach.evolve_policy`（三层学习者画像 + LLM 或规则演化策略）。
"""
from services.agent.workers.base import BaseWorker
from services.meta_coach import evolve_policy


class MetaCoachWorker(BaseWorker):
    role = "meta_coach"
    system_prompt = (
        "你是元教练：基于学习数据复盘，演化学习策略参数与学习者画像。"
        "输出策略版本化的新一版 CoachPolicy。"
    )

    async def _execute(self, db, context: dict, events: list[dict]) -> dict:
        self._emit(events, "收集学习统计并演化策略", pct=20)
        policy = await evolve_policy(db, self.llm_client)
        self._emit(events, f"策略演化完成 v{policy.version}", pct=100)
        return {
            "policy_id": policy.id,
            "name": policy.name,
            "version": policy.version,
            "status": policy.status,
        }

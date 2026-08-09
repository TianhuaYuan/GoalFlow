"""Researcher Worker — 方向调研（为规划提供知识输入）。

外壳：调用 `research.research_topic`（DuckDuckGo 真实联网 + LLM 提炼，失败静默降级）。
topic 缺省时从 context.target_id 的目标标题/描述兜底。
"""
from services.agent.actions import RESEARCH_ACTION, RESEARCH_ACTION_IMPL
from services.agent.workers.base import BaseWorker


class ResearcherWorker(BaseWorker):
    role = "researcher"
    action = RESEARCH_ACTION
    system_prompt = (
        "你是方向调研员：针对学习主题调研可行方向、推荐资源与学习顺序建议，"
        "输出结构化的 directions + order_advice + sources。"
    )

    async def _execute(self, db, context: dict, events: list[dict]) -> dict:
        return (
            await RESEARCH_ACTION_IMPL.execute(
                db,
                context,
                self.llm_client,
                emit=lambda message, pct: self._emit(events, message, pct=pct),
            )
        ).model_dump(mode="json")

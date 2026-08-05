"""Researcher Worker — 方向调研（为规划提供知识输入）。

外壳：调用 `research.research_topic`（DuckDuckGo 真实联网 + LLM 提炼，失败静默降级）。
topic 缺省时从 context.target_id 的目标标题/描述兜底。
"""
from models.target import LearningTarget
from services.agent.workers.base import BaseWorker
from services.research import research_topic


class ResearcherWorker(BaseWorker):
    role = "researcher"
    system_prompt = (
        "你是方向调研员：针对学习主题调研可行方向、推荐资源与学习顺序建议，"
        "输出结构化的 directions + order_advice + sources。"
    )

    async def _execute(self, db, context: dict, events: list[dict]) -> dict:
        topic = (context.get("topic") or "").strip()
        if not topic:
            target_id = context.get("target_id")
            if target_id:
                target = await db.get(LearningTarget, target_id)
                if target is not None:
                    topic = target.title or target.description
        if not topic:
            topic = "Python AI Agent 应用开发"
            self._emit(events, f"无 topic，用默认方向「{topic}」", pct=10)

        self._emit(events, f"调研方向：{topic}", pct=15)
        data = await research_topic(topic, self.llm_client)
        directions = data.get("directions") or []
        self._emit(events, f"调研完成，{len(directions)} 个方向", pct=100)
        return data

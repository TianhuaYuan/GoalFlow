"""Stats Worker — 确定性学习统计（周报数据源）。

纯 DB 聚合，不调 LLM。统计近 7 天作答/正确率 + 总量（资料/任务/FSRS 卡片）。
"""
from datetime import datetime, timedelta

from sqlalchemy import func, select

from models.fsrs import FsrsCard
from models.material import Material
from models.quiz import QuizAttempt
from models.target import LearningTask
from services.agent.workers.base import BaseWorker


class StatsWorker(BaseWorker):
    role = "stats"
    system_prompt = "你是学习数据统计员：从数据库聚合本周学习行为指标，输出确定性数字。"

    async def _execute(self, db, context: dict, events: list[dict]) -> dict:
        self._emit(events, "统计本周学习数据", pct=10)
        week_ago = datetime.now() - timedelta(days=7)

        attempts = (
            await db.execute(
                select(func.count(QuizAttempt.id)).where(QuizAttempt.created_at >= week_ago)
            )
        ).scalar() or 0
        correct = (
            await db.execute(
                select(func.count(QuizAttempt.id)).where(
                    QuizAttempt.created_at >= week_ago,
                    QuizAttempt.is_correct == True,  # noqa: E712
                )
            )
        ).scalar() or 0
        materials = (await db.execute(select(func.count(Material.id)))).scalar() or 0
        tasks_done = (
            await db.execute(
                select(func.count(LearningTask.id)).where(LearningTask.status == "done")
            )
        ).scalar() or 0
        cards = (await db.execute(select(func.count(FsrsCard.id)))).scalar() or 0

        self._emit(events, "统计完成", pct=100)
        return {
            "period": "7d",
            "quiz_attempts": attempts,
            "quiz_correct": correct,
            "accuracy": round(correct / attempts, 3) if attempts else None,
            "materials_total": materials,
            "tasks_done_total": tasks_done,
            "fsrs_cards_total": cards,
        }

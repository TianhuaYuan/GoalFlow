"""MasteryJudge Worker — 重判代码判分的弱作答。

外壳：扫描 `evaluated_by=="code"` 且分数 < 0.8 的作答，LLM 可用时重判。
- `quiz_grader.grade` 无 LLM 时天然降级为 code 判分，重判不会放大 LLM 不可用问题
- 只把 LLM 真重判成功的（evaluated_by=="llm"）回写，防止代码判分覆盖
"""
from sqlalchemy import select

from models.quiz import QuizAttempt, QuizQuestion
from services.agent.workers.base import BaseWorker
from services.quiz_grader import grade


class MasteryJudgeWorker(BaseWorker):
    role = "mastery_judge"
    system_prompt = (
        "你是掌握度裁判：把代码判分的弱作答（简单规则难以准确）交给 LLM 证据化重判，"
        "输出每个得分点的用户原文引用。"
    )

    async def _execute(self, db, context: dict, events: list[dict]) -> dict:
        self._emit(events, "扫描代码判分的弱作答", pct=10)
        result = await db.execute(
            select(QuizAttempt).where(
                QuizAttempt.evaluated_by == "code",
                QuizAttempt.score < 0.8,
            )
        )
        attempts = result.scalars().all()
        if not attempts:
            self._emit(events, "无可重判的弱作答", pct=100)
            return {"scanned": 0, "regraded": 0, "regrades": []}

        regrades: list[dict] = []
        total = len(attempts)
        for idx, attempt in enumerate(attempts):
            question = await db.get(QuizQuestion, attempt.question_id)
            if question is None:
                continue
            g = await grade(question, attempt.user_answer, self.llm_client)
            if g.evaluated_by == "llm":
                regrades.append(
                    {
                        "attempt_id": attempt.id,
                        "topic": attempt.topic,
                        "old_score": attempt.score,
                        "new_score": g.score,
                        "is_correct": g.is_correct,
                    }
                )
                attempt.score = g.score
                attempt.evaluated_by = "llm"
                attempt.is_correct = g.is_correct if g.is_correct is not None else attempt.is_correct
                attempt.judge_feedback = g.feedback
            self._emit(events, f"重判 {idx + 1}/{total}", pct=10 + 80 * (idx + 1) // max(total, 1))

        await db.commit()
        self._emit(events, f"重判完成 {len(regrades)} 条（扫描 {total}）", pct=100)
        return {"scanned": total, "regraded": len(regrades), "regrades": regrades}

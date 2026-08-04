"""BKT（贝叶斯知识追踪，Bayesian Knowledge Tracing）掌握度更新。

移植自 tutor-mcp algorithms/bkt.go（Arnaud Guiovanna，MIT License）。
逐字移植 BKTUpdate 纯函数：正确/错误两分支的贝叶斯后验更新 +
(1-forget) 遗忘转移 + (1-post)*learn 学习项 + clamp(0,1)，
含 bktEpsilon=1e-9 防 NaN（退化输入下 0/0 除法）。

参考：Corbett & Anderson 1995, "Knowledge Tracing: Modeling the
Acquisition of Procedural Knowledge"。
"""

from __future__ import annotations

# bktEpsilon 最小边缘概率：退化输入（如 mastery=0 且 guess=0 时答对）下
# pCorrect 坍缩为 0，0/0 除法产生 NaN，毒化所有下游消费。夹紧到极小正数
# 保持正常输入的更新路径，对 NaN 短路而无行为变化。
BKT_EPSILON = 1e-9

# 默认 BKT 参数（每技能可覆盖，持久化在 skill_topics.p_* 列；None 表示用默认）
DEFAULT_P_LEARN = 0.05  # 未掌握者在一次观测后学会的概率
DEFAULT_P_FORGET = 0.03  # 已掌握者遗忘（回到未掌握）的概率
DEFAULT_P_SLIP = 0.15  # 已掌握者答错的概率（失误率）
DEFAULT_P_GUESS = 0.15  # 未掌握者答对的概率（猜测率）
# 无历史时的先验掌握度（避免从 0 起步触发退化分支）
MIN_PRIOR = 0.1


def _clamp(value: float, low: float, high: float) -> float:
    """夹紧到 [low, high]，对应 bkt.go 的 clamp。"""
    return max(low, min(high, value))


def BKTUpdate(
    p_mastery: float,
    correct: bool,
    *,
    p_learn: float = DEFAULT_P_LEARN,
    p_forget: float = DEFAULT_P_FORGET,
    p_slip: float = DEFAULT_P_SLIP,
    p_guess: float = DEFAULT_P_GUESS,
) -> float:
    """单次观测后的 BKT 后验更新，返回新的掌握度（clamp 到 [0,1]）。

    移植自 tutor-mcp algorithms/bkt.go 的 BKTUpdate。正确/错误两分支：
    - correct:    pCorrect = (1-slip)*p + guess*(1-p)
                  post = (1-slip)*p / pCorrect
    - incorrect:  pIncorrect = slip*p + (1-guess)*(1-p)
                  post = slip*p / pIncorrect
    遗忘转移 + 学习:  new = post*(1-forget) + (1-post)*learn
    退化输入（pCorrect/pIncorrect 为 0）夹紧到 BKT_EPSILON 防 NaN。

    Args:
        p_mastery: 观测前掌握度先验（0-1）。
        correct:   本次观测是否答对（score >= 弱项阈值）。
        p_learn/p_forget/p_slip/p_guess: BKT 参数（默认见模块常量）。
    """
    if correct:
        p_correct_mastery = 1.0 - p_slip
        p_correct_not_mastery = p_guess
        p_correct = p_correct_mastery * p_mastery + p_correct_not_mastery * (1 - p_mastery)
        # Guard against pCorrect==0（如 mastery=0 ∧ guess=0）产生 NaN
        if p_correct < BKT_EPSILON:
            p_correct = BKT_EPSILON
        p_mastery_given_obs = p_correct_mastery * p_mastery / p_correct
    else:
        p_incorrect_mastery = p_slip
        p_incorrect_not_mastery = 1.0 - p_guess
        p_incorrect = p_incorrect_mastery * p_mastery + p_incorrect_not_mastery * (1 - p_mastery)
        # 同上的错误分支守卫（如 mastery=0 ∧ guess=1，或 mastery=1 ∧ slip=0）
        if p_incorrect < BKT_EPSILON:
            p_incorrect = BKT_EPSILON
        p_mastery_given_obs = p_incorrect_mastery * p_mastery / p_incorrect

    new_p_mastery = p_mastery_given_obs * (1 - p_forget) + (1 - p_mastery_given_obs) * p_learn
    return _clamp(new_p_mastery, 0.0, 1.0)

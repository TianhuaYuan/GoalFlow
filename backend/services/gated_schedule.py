"""防回音复习调度（升级自 Feynman-Loop scheduling.py + loop.py 的可复制算法）。

两个核心算法：

- `gated_next_due`：间隔**增长**必须按已过时间比例 earned。刚看完反馈就复讲只能证明
  短期回声（echo），不是记忆保持——所以过早的复习只按"已过时间 / 原间隔"的比例放大
  新间隔；**收缩**（低分）立即生效，失败本身就是真证据，与时机无关。首次复习（无历史
  调度）拿满基于分数的间隔。
- `is_near_verbatim`：字符相似度 ≥0.85 判为"复读"。刻意用**字符相似**而非语义相似——
  换一种表达恰恰是我们想要的（重新表述证明理解）；只有照抄自己旧话才是 echo。
  它是软信号：只改变下一步安排，从不改变分数。

时间约定：本模块统一用 naive UTC（与 DB `FsrsCard` 的存储约定一致），调用方传入的
`now`/prior 时间也应是 naive UTC。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher

_MIN_DAYS = 1.0    # 讲得再完美也会回来（遗忘曲线）
_MAX_DAYS = 30.0   # 完全空白明天再来，而不是永不再来
_REHEARSAL_THRESHOLD = 0.85  # 近逐字检测：字符相似度下限


def _utc_now() -> datetime:
    """naive UTC（与 DB 存储约定一致）。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def compute_next_due(understanding_level: float, *, now: datetime | None = None) -> datetime:
    """由理解度线性推算下次复习时间：u=0 → 1 天（尽快重学），u=1 → 30 天（懂了，放远点）。

    升级自 Feynman-Loop scheduling.py。双向力都在：时间总把你拉回来，理解度决定多久。
    """
    now = now or _utc_now()
    u = max(0.0, min(1.0, understanding_level))  # 收敛进 [0, 1]
    days = _MIN_DAYS + (_MAX_DAYS - _MIN_DAYS) * u
    return now + timedelta(days=days)


def gated_next_due(
    understanding_level: float,
    *,
    now: datetime,
    prior_last_reviewed: datetime | None,
    prior_next_due: datetime | None,
    rehearsed: bool = False,
) -> datetime:
    """防回音 next_due（升级自 Feynman-Loop scheduling.py）。

    间隔增长按已过时间比例 earned：过早复讲只放大实际过掉的那部分原间隔；
    收缩立即生效；首次复习（无历史）拿满分数间隔；rehearsed（近逐字复读）永不延长。
    """
    candidate = compute_next_due(understanding_level, now=now) - now

    if prior_last_reviewed is None or prior_next_due is None:
        return now + candidate
    prior_interval = prior_next_due - prior_last_reviewed
    if prior_interval.total_seconds() <= 0:
        return now + candidate

    if candidate <= prior_interval:  # 收缩：立即生效
        return now + candidate
    if rehearsed:  # 复读：守住原线，永不延长
        return now + prior_interval

    elapsed = now - prior_last_reviewed
    earned = max(0.0, min(1.0, elapsed / prior_interval))
    allowed = prior_interval + (candidate - prior_interval) * earned
    return now + allowed


def is_near_verbatim(a: str | None, b: str | None) -> bool:
    """近逐字重复检测（升级自 Feynman-Loop loop.py）：字符相似度 ≥0.85 判为复读。

    刻意用字符相似而非语义相似：换表达证明理解（正是我们想要的），
    只有照抄自己旧话才是 echo。None 视为不相似。
    """
    if not a or not b:
        return False
    norm = lambda s: " ".join(s.lower().split())  # noqa: E731
    return SequenceMatcher(None, norm(a), norm(b)).ratio() >= _REHEARSAL_THRESHOLD

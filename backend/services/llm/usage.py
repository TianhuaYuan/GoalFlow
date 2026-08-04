"""token 用量记录：按功能标签写 usage_records（token 透明的基础）。

幂等去重（参考 lobe-chat UsageCounter 记账思路 + anything-llm 用量埋点）：
每条记录携带 request_id，同一 request_id 不重复记账——调用方在重试/重放
场景透传同一 request_id 即自动去重；缺省时服务端生成 uuid 保证每条唯一可溯。

model 维度：记录时透传 provider/model，支撑 /api/usage/summary 的 by_model
分模型明细（设计自 lobe-chat UsageCounter.accumulateLLM 的 byModel 记账）。
"""

from __future__ import annotations

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models.usage_record import UsageRecord

logger = logging.getLogger(__name__)


async def record_usage(
    db: AsyncSession,
    *,
    feature: str,
    provider: str = "",
    model: str = "",
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    request_id: str | None = None,
) -> UsageRecord:
    """写入一条 token 用量记录（幂等：同 request_id 只记一次）。

    request_id 缺省时自动生成（uuid4 hex），保证每条记录唯一可溯；
    调用方透传同一 request_id（重试/重放）时返回既有记录，不重复记账。
    prompt/completion 都为 0 时仍记录（特征标记）。
    """
    rid = request_id or uuid.uuid4().hex

    # 幂等：先查后插（唯一索引兜底并发竞态，参考 lobe-chat UsageCounter 记账）
    existing = (
        await db.execute(select(UsageRecord).where(UsageRecord.request_id == rid))
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    record = UsageRecord(
        feature=feature,
        provider=provider,
        model=model,
        prompt_tokens=prompt_tokens or 0,
        completion_tokens=completion_tokens or 0,
        request_id=rid,
    )
    db.add(record)
    try:
        await db.commit()
    except IntegrityError:
        # 并发竞态兜底：另一请求已写入同 request_id，放弃本次、返回既有记录
        await db.rollback()
        existing = (
            await db.execute(select(UsageRecord).where(UsageRecord.request_id == rid))
        ).scalar_one_or_none()
        if existing is not None:
            return existing
        raise
    await db.refresh(record)
    return record

"""token 用量记录：按功能标签写 usage_records（token 透明的基础）。"""

from __future__ import annotations

import logging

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
) -> UsageRecord:
    """写入一条 token 用量记录。prompt/completion 都为 0 时仍记录（特征标记）。"""
    record = UsageRecord(
        feature=feature,
        provider=provider,
        model=model,
        prompt_tokens=prompt_tokens or 0,
        completion_tokens=completion_tokens or 0,
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return record

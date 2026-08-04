"""token 用量查询（/api/usage）：支撑用量面板与预算预警（M8 完善）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.database import get_db
from models.usage_record import UsageRecord

router = APIRouter(prefix="/usage")


@router.get("/records")
async def usage_records(
    feature: str | None = None,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(UsageRecord).order_by(UsageRecord.id.desc()).limit(min(limit, 500))
    if feature:
        stmt = stmt.where(UsageRecord.feature == feature)
    result = await db.execute(stmt)
    return {
        "records": [
            {
                "id": r.id,
                "feature": r.feature,
                "provider": r.provider,
                "model": r.model,
                "prompt_tokens": r.prompt_tokens,
                "completion_tokens": r.completion_tokens,
                "total_tokens": r.total_tokens,
                "request_id": r.request_id,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in result.scalars()
        ]
    }


@router.get("/summary")
async def usage_summary(db: AsyncSession = Depends(get_db)):
    """按功能标签汇总：总 token + 各功能占比（用量面板数据源）。

    by_model 为 additive 明细字段（兼容既有字段）：按 provider+model 分组，
    展示各模型 token 消耗——设计自 lobe-chat UsageCounter.accumulateLLM 的
    byModel 分模型记账（record_usage 已带 model 维度）。
    """
    rows = (
        await db.execute(
            select(
                UsageRecord.feature,
                func.sum(UsageRecord.prompt_tokens),
                func.sum(UsageRecord.completion_tokens),
                func.count(UsageRecord.id),
            ).group_by(UsageRecord.feature)
        )
    ).all()

    items = []
    total = 0
    for feature, pt, ct, cnt in rows:
        item = {
            "feature": feature,
            "prompt_tokens": int(pt or 0),
            "completion_tokens": int(ct or 0),
            "total_tokens": int((pt or 0) + (ct or 0)),
            "calls": int(cnt or 0),
        }
        total += item["total_tokens"]
        items.append(item)

    for item in items:
        item["percentage"] = round(item["total_tokens"] / total * 100, 1) if total else 0.0

    # by_model（additive）：按 provider+model 分组，token 消耗多的在前
    model_rows = (
        await db.execute(
            select(
                UsageRecord.provider,
                UsageRecord.model,
                func.sum(UsageRecord.prompt_tokens),
                func.sum(UsageRecord.completion_tokens),
                func.count(UsageRecord.id),
            )
            .group_by(UsageRecord.provider, UsageRecord.model)
            .order_by(func.sum(UsageRecord.prompt_tokens).desc())
        )
    ).all()
    model_items = []
    for provider, model, pt, ct, cnt in model_rows:
        model_items.append(
            {
                "provider": provider,
                "model": model or "(未标注)",
                "prompt_tokens": int(pt or 0),
                "completion_tokens": int(ct or 0),
                "total_tokens": int((pt or 0) + (ct or 0)),
                "calls": int(cnt or 0),
                "percentage": round(int((pt or 0) + (ct or 0)) / total * 100, 1) if total else 0.0,
            }
        )

    budget = settings.token_budget
    return {
        "total_tokens": total,
        "budget": budget,
        "budget_used_percent": round(total / budget * 100, 1) if budget else 0.0,
        "alert": bool(budget and total >= budget * 0.8),  # 达 80% 预算预警
        "by_feature": items,
        "by_model": model_items,
    }

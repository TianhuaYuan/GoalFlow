"""LLM provider 管理：CRUD + 测试连接（/api/llm）。"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.exceptions import AppError, NotFoundError
from core.url_policy import validate_provider_url
from models.provider import PROVIDER_PRESETS, LLMProvider
from schemas.llm import ProviderCreate, ProviderUpdate, TestResult
from services.llm.client import LLMClient

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/llm")


async def _deactivate_others(db: AsyncSession, keep_id: int) -> None:
    """激活单选：把其他 provider 的 is_active 置 False。"""
    result = await db.execute(select(LLMProvider).where(LLMProvider.id != keep_id))
    for p in result.scalars():
        p.is_active = False


@router.get("/presets")
async def presets():
    """provider 预设（前端向导展示可选供应商与默认地址）。"""
    return {"presets": PROVIDER_PRESETS}


@router.get("/providers")
async def list_providers(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(LLMProvider).order_by(LLMProvider.created_at))
    return {"providers": [p.to_dict() for p in result.scalars()]}


@router.get("/active")
async def get_active(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(LLMProvider).where(LLMProvider.is_active == True))  # noqa: E712
    provider = result.scalars().first()
    if provider is None:
        return {"provider": None}
    return {"provider": provider.to_dict()}


@router.get("/providers/{provider_id}")
async def get_provider(provider_id: int, db: AsyncSession = Depends(get_db)):
    provider = await db.get(LLMProvider, provider_id)
    if provider is None:
        raise NotFoundError("Provider 不存在")
    return provider.to_dict()


@router.post("/providers")
async def create_provider(body: ProviderCreate, db: AsyncSession = Depends(get_db)):
    base_url = body.base_url
    if not base_url:
        preset = PROVIDER_PRESETS.get(body.provider_type)
        if preset is None:
            raise AppError(f"未知 provider_type={body.provider_type}，请提供 base_url")
        base_url = preset["base_url"]
    base_url = validate_provider_url(base_url)

    # 激活单选：新激活者成为唯一 active
    if body.is_active:
        await _deactivate_others(db, keep_id=-1)

    provider = LLMProvider(
        name=body.name,
        provider_type=body.provider_type,
        base_url=base_url,
        api_key=body.api_key,
        model=body.model,
        is_active=body.is_active,
    )
    db.add(provider)
    await db.commit()
    await db.refresh(provider)
    return provider.to_dict()


@router.put("/providers/{provider_id}")
async def update_provider(provider_id: int, body: ProviderUpdate, db: AsyncSession = Depends(get_db)):
    provider = await db.get(LLMProvider, provider_id)
    if provider is None:
        raise NotFoundError("Provider 不存在")

    if body.is_active:
        await _deactivate_others(db, keep_id=provider_id)

    updates = body.model_dump(exclude_unset=True)
    if "base_url" in updates and updates["base_url"]:
        updates["base_url"] = validate_provider_url(updates["base_url"])
    for key, value in updates.items():
        if key == "is_active":
            continue
        setattr(provider, key, value)
    if body.is_active is not None:
        provider.is_active = body.is_active

    await db.commit()
    await db.refresh(provider)
    return provider.to_dict()


@router.delete("/providers/{provider_id}")
async def delete_provider(provider_id: int, db: AsyncSession = Depends(get_db)):
    provider = await db.get(LLMProvider, provider_id)
    if provider is None:
        raise NotFoundError("Provider 不存在")
    await db.delete(provider)
    await db.commit()
    return {"ok": True}


@router.post("/providers/{provider_id}/test", response_model=TestResult)
async def test_provider(provider_id: int, db: AsyncSession = Depends(get_db)):
    provider = await db.get(LLMProvider, provider_id)
    if provider is None:
        raise NotFoundError("Provider 不存在")

    client = LLMClient(
        base_url=provider.base_url,
        api_key=provider.api_key,
        model=provider.model,
    )
    try:
        content, usage = await client.chat(
            [
                {"role": "system", "content": "你是连接测试助手。"},
                {"role": "user", "content": "请只回复：连接成功"},
            ],
            temperature=0,
        )
        return TestResult(ok=True, message=content, usage=usage.to_dict())
    except Exception as e:  # noqa: BLE001
        logger.warning("provider %d 测试失败: %s", provider_id, e)
        raise AppError(f"连接失败：{e}", status_code=502, error_code="llm_connect_failed")

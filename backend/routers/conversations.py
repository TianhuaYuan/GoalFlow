"""对话：会话 CRUD + SSE 流式问答（/api/conversations）。

SSE 事件协议：
- message_start: 流开始 {conversation_id, message_id}
- token: 增量文本 {delta}
- done: 结束 {message_id, content, usage}
- error: 失败 {message}
"""

from __future__ import annotations

import json
import logging
from typing import AsyncIterator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.error_types import classify_error
from core.exceptions import AppError, NotFoundError
from models.conversation import Conversation, Message
from models.provider import LLMProvider
from models.skill import SkillTopic
from schemas.chat import ChatRequest, ConversationCreate
from services.conversation_compressor import compress_history
from services.llm.client import LLMClient
from services.llm.usage import record_usage
from services.profile import get_or_create_profile
from services.rag.index import search

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/conversations")

SYSTEM_PROMPT = (
    "你是 Cortex 学习助手：一个帮助用户规划学习路径、诊断知识盲区的本地 AI。"
    "回答要清晰、结构化，面向程序员学习者。"
    "如果提供了用户上下文（画像/薄弱点/知识库资料），请基于它们回答。"
)

_HISTORY_LIMIT = 30  # 组装上下文时携带的历史消息条数

# 错误分类 → 面向用户的中文提示（Cline 分层错误设计）
_ERROR_HINT = {
    "auth": "API Key 无效或已过期，请到设置页检查",
    "rate_limit": "触发限流，请稍后再试",
    "timeout": "LLM 响应超时",
    "network": "网络连接失败，请检查网络",
    "non_retryable": "请求参数有误",
    "unknown": "生成失败",
}


async def _build_system_prompt(db: AsyncSession, user_message: str) -> str:
    """有上下文问答：注入画像（pinned）+ 薄弱点 + 知识库向量检索。

    借鉴 AnythingLLM/Cline 的上下文组装顺序：固定画像 → 向量检索 → 历史。
    """
    prompt = SYSTEM_PROMPT
    parts: list[str] = []

    # 1. 画像（确定性注入）
    try:
        profile = await get_or_create_profile(db)
        if profile.goal:
            parts.append(f"学习目标：{profile.goal}")
        if profile.background:
            parts.append(f"背景：{profile.background}")
    except Exception as e:  # noqa: BLE001
        logger.warning("注入画像失败: %s", e)

    # 2. 当前薄弱点
    try:
        weak_result = await db.execute(select(SkillTopic).where(SkillTopic.status == "weak"))
        weak = weak_result.scalars().all()
        if weak:
            parts.append("当前薄弱点：" + "、".join(t.name for t in weak))
    except Exception as e:  # noqa: BLE001
        logger.warning("注入薄弱点失败: %s", e)

    # 3. 知识库向量检索（基于本次用户消息）
    try:
        results = search(user_message, k=3)
        if results:
            chunks = "\n".join(f"[{r['title']}] {r['content'][:200]}" for r in results)
            parts.append(f"相关学习资料：\n{chunks}")
    except Exception as e:  # noqa: BLE001
        logger.warning("注入知识库失败: %s", e)

    if parts:
        prompt += "\n\n--- 用户上下文 ---\n" + "\n".join(parts)
    return prompt


async def _get_active_provider(db: AsyncSession) -> LLMProvider:
    result = await db.execute(select(LLMProvider).where(LLMProvider.is_active == True))  # noqa: E712
    provider = result.scalars().first()
    if provider is None:
        raise AppError("尚未配置可用的 LLM Provider，请先到设置页完成配置", status_code=400, error_code="provider_not_configured")
    return provider


def _sse(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("")
async def create_conversation(body: ConversationCreate, db: AsyncSession = Depends(get_db)):
    conv = Conversation(title=body.title or "新对话")
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return {"conversation": {"id": conv.id, "title": conv.title, "created_at": conv.created_at.isoformat()}}


@router.get("")
async def list_conversations(db: AsyncSession = Depends(get_db)):
    """会话列表（含消息数与最后更新时间），按最近活跃排序。"""
    count_subq = (
        select(Message.conversation_id, func.count(Message.id).label("cnt"))
        .group_by(Message.conversation_id)
        .subquery()
    )
    stmt = (
        select(Conversation, func.coalesce(count_subq.c.cnt, 0))
        .outerjoin(count_subq, Conversation.id == count_subq.c.conversation_id)
        .order_by(Conversation.updated_at.desc())
    )
    result = await db.execute(stmt)
    rows = result.all()
    return {
        "conversations": [
            {
                "id": c.id,
                "title": c.title,
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "updated_at": c.updated_at.isoformat() if c.updated_at else None,
                "message_count": cnt,
            }
            for c, cnt in rows
        ]
    }


@router.get("/{conversation_id}")
async def get_conversation(conversation_id: int, db: AsyncSession = Depends(get_db)):
    conv = await db.get(Conversation, conversation_id)
    if conv is None:
        raise NotFoundError("会话不存在")
    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.id)
    )
    messages = [
        {"id": m.id, "role": m.role, "content": m.content, "created_at": m.created_at.isoformat()}
        for m in result.scalars()
    ]
    return {
        "conversation": {
            "id": conv.id,
            "title": conv.title,
            "created_at": conv.created_at.isoformat() if conv.created_at else None,
        },
        "messages": messages,
    }


@router.delete("/{conversation_id}")
async def delete_conversation(conversation_id: int, db: AsyncSession = Depends(get_db)):
    conv = await db.get(Conversation, conversation_id)
    if conv is None:
        raise NotFoundError("会话不存在")
    await db.delete(conv)
    await db.commit()
    return {"ok": True}


@router.post("/{conversation_id}/chat")
async def chat(conversation_id: int, body: ChatRequest, db: AsyncSession = Depends(get_db)):
    """SSE 流式问答：保存用户消息 → 组装上下文 → 流式生成 → 存助手消息 + 用量。"""
    conv = await db.get(Conversation, conversation_id)
    if conv is None:
        raise NotFoundError("会话不存在")

    provider = await _get_active_provider(db)

    # 提前创建 LLM 客户端（上下文压缩也用它）
    client = LLMClient(
        base_url=provider.base_url,
        api_key=provider.api_key,
        model=provider.model,
    )

    # 1. 保存用户消息
    user_msg = Message(conversation_id=conversation_id, role="user", content=body.content)
    db.add(user_msg)
    await db.commit()
    await db.refresh(user_msg)
    user_message_id = user_msg.id

    # 2. 组装上下文：system + 历史（不含刚插入的用户消息之前的全部）+ 本次
    hist_result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.id.desc())
        .limit(_HISTORY_LIMIT)
    )
    history = list(reversed(list(hist_result.scalars())))
    # 去掉刚插入的 user 消息，避免重复
    history = [m for m in history if m.id != user_message_id]
    system_prompt = await _build_system_prompt(db, body.content)
    hist_dicts = [{"role": m.role, "content": m.content} for m in history]

    # 上下文压缩（AnythingLLM/Cline 参考）：历史超限 → 早期摘要化，只保留最近
    summary = await compress_history(hist_dicts, client)
    if summary:
        system_prompt += f"\n\n{summary}"
        from services.conversation_compressor import COMPRESS_KEEP

        hist_dicts = hist_dicts[-COMPRESS_KEEP:]

    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(hist_dicts)
    messages.append({"role": "user", "content": body.content})

    async def event_stream() -> AsyncIterator[str]:
        # 提前创建 assistant 占位记录
        assistant_msg = Message(conversation_id=conversation_id, role="assistant", content="")
        db.add(assistant_msg)
        await db.commit()
        await db.refresh(assistant_msg)
        assistant_message_id = assistant_msg.id

        yield _sse(
            {
                "type": "message_start",
                "conversation_id": conversation_id,
                "message_id": assistant_message_id,
            }
        )

        parts: list[str] = []
        usage = None
        try:
            async for delta, chunk_usage in client.stream_chat(messages):
                if delta is not None:
                    parts.append(delta)
                    yield _sse({"type": "token", "delta": delta})
                if chunk_usage is not None:
                    usage = chunk_usage
        except Exception as e:  # noqa: BLE001
            logger.error("对话流式失败 conv=%s: %s", conversation_id, e, exc_info=True)
            assistant_msg.content = "".join(parts)
            await db.commit()
            # 错误分类（Cline 分层错误设计）：error_type 供前端渲染专项提示
            error_type = classify_error(e).value
            hint = _ERROR_HINT.get(error_type, "生成失败")
            yield _sse({"type": "error", "error_type": error_type, "message": f"{hint}：{e}"})
            return

        content = "".join(parts)
        assistant_msg.content = content
        await db.commit()

        # 记录 token 用量（按功能标签 feature=对话）
        prompt_tokens = usage.prompt_tokens if usage else 0
        completion_tokens = usage.completion_tokens if usage else 0
        if prompt_tokens or completion_tokens:
            try:
                await record_usage(
                    db,
                    feature="对话",
                    provider=provider.provider_type,
                    model=provider.model,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                )
            except Exception as e:  # noqa: BLE001
                logger.warning("记录用量失败: %s", e)

        yield _sse(
            {
                "type": "done",
                "message_id": assistant_message_id,
                "content": content,
                "usage": usage.to_dict() if usage else None,
            }
        )

    return StreamingResponse(event_stream(), media_type="text/event-stream")

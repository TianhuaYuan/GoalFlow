"""对话：会话 CRUD + SSE 流式问答（/api/conversations）。

SSE 事件协议：
- message_start: 流开始 {conversation_id, message_id}
- token: 增量文本 {delta}
- done: 结束 {message_id, content, usage}
- error: 失败 {message}
所有事件统一携带 {seq, ts, epoch}（ts/seq/epoch reducer）：seq 单调递增、
ts ISO 时间戳、epoch 本次流式连接代（连接开始生成），前端据此重组乱序/去重。

上下文组装（AnythingLLM/Cline 参考）：system 注入顺序固定为
画像（pinned）→ 薄弱点 → 知识库向量 → 历史引用源回填（fillSourceWindow）；
历史压缩切分只在 turn 边界（cherry-studio janitor groupIntoTurns），不拆散工具对。
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import AsyncIterator

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.error_types import classify_error
from core.exceptions import AppError, NotFoundError
from models.conversation import Conversation, ConversationAttachment, Message
from models.material import Material
from models.provider import LLMProvider
from models.skill import SkillTopic
from schemas.chat import ChatRequest, ConversationCreate, ConversationUpdate
from services.conversation_compressor import (
    DEFAULT_CONTEXT_WINDOW,
    allocate_budget,
    compress_history,
    slice_recent_turns,
    trim_history,
    trim_to_budget,
)
from services.llm.client import LLMClient, parse_model_provider
from services.llm.usage import record_usage
from services.learning_loop import record_learning_event
from services.profile import get_or_create_profile
from services.rag.index import search
from services.uploaded_materials import import_upload_as_material

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/conversations")

SYSTEM_PROMPT = (
    "你是 Cortex 学习助手：一个帮助用户规划学习路径、诊断知识盲区的本地 AI。"
    "回答要清晰、结构化，面向程序员学习者。"
    "如果提供了用户上下文（画像/薄弱点/知识库资料），请基于它们回答。"
)

_HISTORY_LIMIT = 30  # 组装上下文时携带的历史消息条数
_DEFAULT_CONVERSATION_TITLE = "新对话"
_ATTACHMENT_MAX_CHARS = 4000


def _conversation_payload(conv: Conversation) -> dict:
    return {
        "id": conv.id,
        "title": conv.title,
        "created_at": conv.created_at.isoformat() if conv.created_at else None,
        "updated_at": conv.updated_at.isoformat() if conv.updated_at else None,
    }


def _attachment_payload(attachment: ConversationAttachment, material: Material, *, chars: int | None = None) -> dict:
    return {
        "id": attachment.id,
        "material_id": material.id,
        "name": attachment.display_name,
        "chars": len(material.content) if chars is None else chars,
        "created_at": attachment.created_at.isoformat() if attachment.created_at else None,
    }


def derive_conversation_title(content: str) -> str:
    normalized = " ".join(content.split())
    return normalized[:32].rstrip("，。；：,.!！?？") or _DEFAULT_CONVERSATION_TITLE


async def _attachment_context(
    db: AsyncSession,
    conversation_id: int,
    attachment_ids: list[int],
) -> str:
    if not attachment_ids:
        return ""
    result = await db.execute(
        select(ConversationAttachment, Material)
        .join(Material, Material.id == ConversationAttachment.material_id)
        .where(
            ConversationAttachment.conversation_id == conversation_id,
            ConversationAttachment.id.in_(attachment_ids),
        )
    )
    rows = result.all()
    if len(rows) != len(set(attachment_ids)):
        raise NotFoundError("Attachment not found in this conversation")
    return "\n\n".join(
        f"[Attached file: {attachment.display_name}]\n{material.content[:_ATTACHMENT_MAX_CHARS]}"
        for attachment, material in rows
    )

# 错误分类 → 面向用户的中文提示（Cline 分层错误设计）
_ERROR_HINT = {
    "auth": "API Key 无效或已过期，请到设置页检查",
    "rate_limit": "触发限流，请稍后再试",
    "timeout": "LLM 响应超时",
    "network": "网络连接失败，请检查网络",
    "non_retryable": "请求参数有误",
    "unknown": "生成失败",
}


def fill_source_window(
    user_message: str,
    history: list | None = None,
    n_docs: int = 3,
    current_results: list[dict] | None = None,
) -> list[dict]:
    """历史引用源回填（移植自 anything-llm fillSourceWindow）。

    当前消息向量检索不足 n_docs 个片段时，用历史消息内容反向检索知识库，
    把历史中被引用的源文档片段回填进上下文窗口，去重（按 doc id）。
    只返回需回填的新片段（不含 current_results，避免与"相关学习资料"段重复注入）。

    失败安全：检索不到或任何一步异常都返回空列表，不影响对话。
    history 元素可为 dict（role/content）或 ORM Message 对象。
    """
    try:
        current = current_results if current_results is not None else search(user_message, k=n_docs)
        if not history or len(current) >= n_docs:
            return []
        seen = {r["id"] for r in current}
        backfill: list[dict] = []
        budget = n_docs - len(current)
        for msg in reversed(history):
            if len(backfill) >= budget:
                break
            content = msg.get("content") if isinstance(msg, dict) else getattr(msg, "content", "")
            if not content or not content.strip():
                continue
            for hit in search(content[:200], k=budget):
                if len(backfill) >= budget:
                    break
                if hit["id"] in seen:
                    continue
                seen.add(hit["id"])
                backfill.append(hit)
        return backfill
    except Exception as e:  # noqa: BLE001
        logger.warning("历史引用源回填失败: %s", e)
        return []


async def _build_system_prompt(
    db: AsyncSession,
    user_message: str,
    history: list | None = None,
) -> str:
    """有上下文问答：注入画像（pinned）+ 薄弱点 + 知识库向量 + 历史引用源回填。

    借鉴 AnythingLLM/Cline 的上下文组装顺序：固定画像 → 向量检索 → 历史。
    注入顺序固定：画像 → 薄弱点 → 知识库向量（相关学习资料）→ 历史引用源
    （fill_source_window 回填的历史中被引用片段）。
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
    results: list[dict] = []
    try:
        results = search(user_message, k=3)
        if results:
            chunks = "\n".join(f"[{r['title']}] {r['content'][:200]}" for r in results)
            parts.append(f"相关学习资料：\n{chunks}")
    except Exception as e:  # noqa: BLE001
        logger.warning("注入知识库失败: %s", e)

    # 4. 历史引用源回填（anything-llm fillSourceWindow）：历史中被引用的源片段
    try:
        backfill = fill_source_window(user_message, history=history, current_results=results)
        if backfill:
            chunks = "\n".join(f"[{r['title']}] {r['content'][:200]}" for r in backfill)
            parts.append(f"历史引用源：\n{chunks}")
    except Exception as e:  # noqa: BLE001
        logger.warning("注入历史引用源失败: %s", e)

    if parts:
        prompt += "\n\n--- 用户上下文 ---\n" + "\n".join(parts)
    return prompt


async def _get_active_provider(db: AsyncSession) -> LLMProvider:
    result = await db.execute(select(LLMProvider).where(LLMProvider.is_active == True))  # noqa: E712
    provider = result.scalars().first()
    if provider is None:
        raise AppError("尚未配置可用的 LLM Provider，请先到设置页完成配置", status_code=400, error_code="provider_not_configured")
    return provider


async def _find_provider(db: AsyncSession, ref: str) -> LLMProvider | None:
    """按 数字 id / name / provider_type 解析 provider 引用（复合 key 用）。"""
    if ref.isdigit():
        p = await db.get(LLMProvider, int(ref))
        if p is not None:
            return p
    result = await db.execute(
        select(LLMProvider).where(
            (LLMProvider.name == ref) | (LLMProvider.provider_type == ref)
        )
    )
    return result.scalars().first()


async def _resolve_provider(db: AsyncSession, model_ref: str | None) -> tuple[LLMProvider, str]:
    """解析模型引用 → (provider, 实际模型名)。

    支持 model@providerId 复合 key（移植自 NextChat getModelProvider）：
    - 带 '@' 且 providerId 可解析时，用该 provider（不依赖 is_active 单选），
      实际模型名取复合 key 的 model 部分；
    - 无复合 key 或 providerId 解析不到时回退现有单选逻辑（is_active 唯一 provider）。
    """
    if model_ref:
        model_name, provider_ref = parse_model_provider(model_ref)
        if provider_ref:
            provider = await _find_provider(db, provider_ref)
            if provider is None:
                raise AppError(
                    f"未找到 providerId={provider_ref} 对应的 Provider",
                    status_code=400,
                    error_code="provider_not_found",
                )
            return provider, model_name
    provider = await _get_active_provider(db)
    return provider, provider.model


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
    await db.execute(
        delete(ConversationAttachment).where(ConversationAttachment.conversation_id == conversation_id)
    )
    await db.delete(conv)
    await db.commit()
    return {"ok": True}


@router.patch("/{conversation_id}")
async def update_conversation(
    conversation_id: int,
    body: ConversationUpdate,
    db: AsyncSession = Depends(get_db),
):
    conv = await db.get(Conversation, conversation_id)
    if conv is None:
        raise NotFoundError("Conversation not found")
    title = " ".join(body.title.split())
    if not title:
        raise AppError("Conversation title cannot be empty", error_code="invalid_title")
    conv.title = title
    await db.commit()
    await db.refresh(conv)
    return {"conversation": _conversation_payload(conv)}


@router.get("/{conversation_id}/attachments")
async def list_attachments(conversation_id: int, db: AsyncSession = Depends(get_db)):
    conv = await db.get(Conversation, conversation_id)
    if conv is None:
        raise NotFoundError("Conversation not found")
    result = await db.execute(
        select(ConversationAttachment, Material)
        .join(Material, Material.id == ConversationAttachment.material_id)
        .where(ConversationAttachment.conversation_id == conversation_id)
        .order_by(ConversationAttachment.id)
    )
    return {"attachments": [_attachment_payload(attachment, material) for attachment, material in result.all()]}


@router.post("/{conversation_id}/attachments", status_code=201)
async def upload_attachment(
    conversation_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    conv = await db.get(Conversation, conversation_id)
    if conv is None:
        raise NotFoundError("Conversation not found")

    uploaded = await import_upload_as_material(file, topic="conversation", db=db)
    existing = (
        await db.execute(
            select(ConversationAttachment).where(
                ConversationAttachment.conversation_id == conversation_id,
                ConversationAttachment.material_id == uploaded.material.id,
            )
        )
    ).scalars().first()
    if existing is None:
        existing = ConversationAttachment(
            conversation_id=conversation_id,
            material_id=uploaded.material.id,
            display_name=file.filename or uploaded.material.title,
        )
        db.add(existing)
        await db.commit()
        await db.refresh(existing)
    return {
        "attachment": _attachment_payload(existing, uploaded.material, chars=uploaded.chars),
        "deduplicated": uploaded.deduplicated,
    }


@router.delete("/{conversation_id}/attachments/{attachment_id}")
async def delete_attachment(
    conversation_id: int,
    attachment_id: int,
    db: AsyncSession = Depends(get_db),
):
    attachment = await db.get(ConversationAttachment, attachment_id)
    if attachment is None or attachment.conversation_id != conversation_id:
        raise NotFoundError("Attachment not found")
    await db.delete(attachment)
    await db.commit()
    return {"ok": True}


@router.post("/{conversation_id}/chat")
async def chat(conversation_id: int, body: ChatRequest, db: AsyncSession = Depends(get_db)):
    """SSE 流式问答：保存用户消息 → 组装上下文 → 流式生成 → 存助手消息 + 用量。"""
    conv = await db.get(Conversation, conversation_id)
    if conv is None:
        raise NotFoundError("会话不存在")

    # 模型引用解析：支持 "model@providerId" 复合 key，缺省回退激活 provider
    attachment_context = await _attachment_context(db, conversation_id, body.attachment_ids)
    previous_user_messages = await db.scalar(
        select(func.count(Message.id)).where(
            Message.conversation_id == conversation_id,
            Message.role == "user",
        )
    )

    provider, model_name = await _resolve_provider(db, body.model)

    # 提前创建 LLM 客户端（上下文压缩也用它）
    client = LLMClient(
        base_url=provider.base_url,
        api_key=provider.api_key,
        model=model_name,
    )

    # 本次请求唯一 id：供 usage 幂等去重（重试/重放同 id 不重复记账）
    request_id = uuid.uuid4().hex

    # 1. 保存用户消息
    user_msg = Message(conversation_id=conversation_id, role="user", content=body.content)
    db.add(user_msg)
    await db.commit()
    await db.refresh(user_msg)
    user_message_id = user_msg.id
    await record_learning_event(
        db,
        event_type="chat.message",
        source="conversation",
        subject=conv.title,
        payload={"conversation_id": conversation_id, "message_id": user_message_id},
        idempotency_key=f"chat:message:{user_message_id}",
    )
    await db.commit()
    if previous_user_messages == 0 and conv.title == _DEFAULT_CONVERSATION_TITLE:
        conv.title = derive_conversation_title(body.content)
        await db.commit()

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
    system_prompt = await _build_system_prompt(db, body.content, history)
    if attachment_context:
        system_prompt += f"\n\n--- Current conversation attachments ---\n{attachment_context}"
    hist_dicts = [{"role": m.role, "content": m.content} for m in history]

    # 上下文压缩（AnythingLLM/Cline 参考）：历史超限 → 早期摘要化，只保留最近
    # 切分只在 turn 边界（cherry-studio janitor groupIntoTurns），不拆散工具对/问答对
    summary = await compress_history(hist_dicts, client)
    if summary:
        system_prompt += f"\n\n{summary}"
        hist_dicts = slice_recent_turns(hist_dicts)

    # 15/15/70 token 预算压缩（anything-llm cannonball）：system/history/user 分桶
    # system 15% / history 15% / user（当前问题）70%；超预算从中间双向删、优先保留最近
    system_budget, history_budget, user_budget = allocate_budget(DEFAULT_CONTEXT_WINDOW)
    system_prompt = trim_to_budget(system_prompt, system_budget)
    hist_dicts = trim_history(hist_dicts, history_budget)
    user_content = trim_to_budget(body.content, user_budget)

    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(hist_dicts)
    messages.append({"role": "user", "content": user_content})

    async def event_stream() -> AsyncIterator[str]:
        # 本次流式连接的代（epoch）与单调 seq：前端据此重组乱序/去重。
        # 所有 _sse 事件统一注入 {seq, ts, epoch}，原事件 type 与 payload 字段不变。
        epoch = uuid.uuid4().hex
        seq = 0

        def emit(evt: dict) -> str:
            nonlocal seq
            evt["seq"] = seq
            evt["ts"] = datetime.now(timezone.utc).isoformat()
            evt["epoch"] = epoch
            seq += 1
            return _sse(evt)

        # 提前创建 assistant 占位记录
        assistant_msg = Message(conversation_id=conversation_id, role="assistant", content="")
        db.add(assistant_msg)
        await db.commit()
        await db.refresh(assistant_msg)
        assistant_message_id = assistant_msg.id

        yield emit(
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
                    yield emit({"type": "token", "delta": delta})
                if chunk_usage is not None:
                    usage = chunk_usage
        except Exception as e:  # noqa: BLE001
            logger.error("对话流式失败 conv=%s: %s", conversation_id, e, exc_info=True)
            assistant_msg.content = "".join(parts)
            await db.commit()
            # 错误分类（Cline 分层错误设计）：error_type 供前端渲染专项提示
            error_type = classify_error(e).value
            hint = _ERROR_HINT.get(error_type, "生成失败")
            yield emit({"type": "error", "error_type": error_type, "message": f"{hint}：{e}"})
            return

        content = "".join(parts)
        assistant_msg.content = content
        await db.commit()

        # 记录 token 用量（按功能标签 feature=对话；request_id 幂等去重）
        prompt_tokens = usage.prompt_tokens if usage else 0
        completion_tokens = usage.completion_tokens if usage else 0
        if prompt_tokens or completion_tokens:
            try:
                await record_usage(
                    db,
                    feature="对话",
                    provider=provider.provider_type,
                    model=model_name,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    request_id=request_id,
                )
            except Exception as e:  # noqa: BLE001
                logger.warning("记录用量失败: %s", e)

        yield emit(
            {
                "type": "done",
                "message_id": assistant_message_id,
                "content": content,
                "usage": usage.to_dict() if usage else None,
            }
        )

    return StreamingResponse(event_stream(), media_type="text/event-stream")

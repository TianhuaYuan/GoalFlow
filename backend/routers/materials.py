"""知识库双通道（/api/materials）：AI 生成 + 用户导入 + 向量检索 + 纠错反馈。"""

from __future__ import annotations

import hashlib
import io
import logging
from pathlib import Path

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.database import get_db
from core.exceptions import AppError, NotFoundError
from models.material import Material
from models.provider import LLMProvider
from schemas.material import MaterialFavorite, MaterialFeedback, MaterialGenerate, MaterialImport
from services.llm.client import LLMClient
from services.llm.usage import record_usage
from services.material_generator import generate_material
from services.rag.index import delete_document, index_document, search

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/materials")


async def _get_llm_client(db: AsyncSession) -> LLMClient | None:
    result = await db.execute(select(LLMProvider).where(LLMProvider.is_active == True))  # noqa: E712
    provider = result.scalars().first()
    if provider is None:
        return None
    return LLMClient(base_url=provider.base_url, api_key=provider.api_key, model=provider.model)


@router.get("")
async def list_materials(
    favorite_only: bool = False,
    db: AsyncSession = Depends(get_db),
):
    """资料列表。favorite_only=true 时只返回已收藏（默认返回全部，兼容旧调用）。"""
    stmt = select(Material).order_by(Material.id.desc()).limit(100)
    if favorite_only:
        stmt = stmt.where(Material.favorite.is_(True))
    result = await db.execute(stmt)
    return {"materials": [m.to_dict() for m in result.scalars()]}


@router.post("/generate")
async def generate(body: MaterialGenerate, db: AsyncSession = Depends(get_db)):
    """AI 生成资料（LLM，可溯源）→ 落库 + 向量索引。"""
    llm_client = await _get_llm_client(db)
    data = await generate_material(body.topic, llm_client)

    content_hash = hashlib.sha256(f"{body.topic}|{data['title']}".encode()).hexdigest()
    sources = data.get("sources") or []
    source_url = sources[0].get("url", "") if sources else ""
    material = Material(
        content_hash=content_hash,
        title=data["title"],
        content=data["content"],
        source="generated",
        source_url=source_url,
        topic=body.topic,
    )
    db.add(material)
    await db.commit()
    await db.refresh(material)

    index_document(str(material.id), material.title, material.content, material.topic)

    if llm_client is not None:
        try:
            await record_usage(db, feature="生成资料", provider="llm", model=llm_client.model)
        except Exception:  # noqa: BLE001
            pass

    return {"material": material.to_dict(), "sources": sources}


@router.post("/import")
async def import_material(body: MaterialImport, db: AsyncSession = Depends(get_db)):
    """用户导入资料（文本）→ 落库 + 向量索引（知识库感知）。"""
    content_hash = hashlib.sha256(body.content.strip().encode()).hexdigest()
    dup = (
        await db.execute(select(Material).where(Material.content_hash == content_hash))
    ).scalars().first()
    if dup is not None:
        return {"material": dup.to_dict(), "deduplicated": True}

    material = Material(
        content_hash=content_hash,
        title=body.title,
        content=body.content,
        source="imported",
        topic=body.topic or "",
    )
    db.add(material)
    await db.commit()
    await db.refresh(material)

    index_document(str(material.id), material.title, material.content, material.topic)
    return {"material": material.to_dict(), "deduplicated": False}


@router.post("/upload")
async def upload_material(
    file: UploadFile = File(...),
    topic: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """用户导入文件（PDF/TXT/MD）→ 解析文本 → 入库 + 向量索引。

    原始文件保存在 uploads/ 目录（数据主权，可随备份带走）。
    """
    raw = await file.read()
    if len(raw) > 10 * 1024 * 1024:
        raise AppError("文件过大（>10MB）", status_code=413, error_code="file_too_large")

    filename = file.filename or "untitled"
    suffix = Path(filename).suffix.lower()

    # 解析文本
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(raw))
            content = "\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception as e:  # noqa: BLE001
            raise AppError(f"PDF 解析失败：{e}", status_code=400, error_code="pdf_parse_failed")
    elif suffix in (".txt", ".md"):
        content = raw.decode("utf-8", errors="replace")
    else:
        raise AppError(f"暂不支持 {suffix} 格式（支持 pdf/txt/md）", status_code=400, error_code="unsupported_type")

    if len(content.strip()) < 10:
        raise AppError("文件内容过少，无法提取有效文本", status_code=400, error_code="empty_content")

    # 原始文件归档
    uploads = settings.data_dir / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    safe_name = f"{int(__import__('time').time())}-{filename.replace('/', '_')}"
    (uploads / safe_name).write_bytes(raw)

    # 幂等入库
    content_hash = hashlib.sha256(content.strip().encode()).hexdigest()
    dup = (await db.execute(select(Material).where(Material.content_hash == content_hash))).scalars().first()
    if dup is not None:
        return {"material": dup.to_dict(), "deduplicated": True, "original": safe_name}

    material = Material(
        content_hash=content_hash,
        title=Path(filename).stem,
        content=content,
        source="imported",
        topic=topic or "",
    )
    db.add(material)
    await db.commit()
    await db.refresh(material)

    index_document(str(material.id), material.title, material.content, material.topic)
    return {"material": material.to_dict(), "deduplicated": False, "original": safe_name, "chars": len(content)}


@router.get("/search")
async def search_materials(
    q: str,
    topic: str | None = None,
    k: int = 5,
):
    """向量检索知识库（有上下文问答/资料检索用）。"""
    results = search(q, k=k, topic=topic)
    return {"results": results}


@router.post("/{material_id}/feedback")
async def feedback(material_id: int, body: MaterialFeedback, db: AsyncSession = Depends(get_db)):
    """用户纠错反馈：内容有误则标记并从向量库移除（防止污染后续检索）。"""
    material = await db.get(Material, material_id)
    if material is None:
        raise NotFoundError("资料不存在")
    if not body.correct:
        # 有误：从向量库删除（不删原记录，保留溯源）
        delete_document(str(material.id))
        material.content = material.content + "\n\n[已标记错误]"
        await db.commit()
        return {"ok": True, "removed_from_index": True}
    return {"ok": True, "removed_from_index": False}


@router.post("/{material_id}/favorite")
async def set_favorite(
    material_id: int,
    body: MaterialFavorite,
    db: AsyncSession = Depends(get_db),
):
    """收藏/取消收藏资料（搜索收藏星标），返回更新后的资料。"""
    material = await db.get(Material, material_id)
    if material is None:
        raise NotFoundError("资料不存在")
    material.favorite = body.favorite
    await db.commit()
    await db.refresh(material)
    return material.to_dict()

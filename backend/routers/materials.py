"""Knowledge materials: generate, import, upload, search and feedback."""

from __future__ import annotations

import hashlib
import logging

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.exceptions import NotFoundError
from models.material import Material
from models.provider import LLMProvider
from schemas.material import MaterialFavorite, MaterialFeedback, MaterialGenerate, MaterialImport
from services.learning_loop import record_learning_event
from services.llm.client import LLMClient
from services.llm.usage import record_usage
from services.material_generator import generate_material
from services.rag.index import delete_document, index_document, search
from services.uploaded_materials import import_upload_as_material

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/materials")


async def _get_llm_client(db: AsyncSession) -> LLMClient | None:
    result = await db.execute(select(LLMProvider).where(LLMProvider.is_active == True))  # noqa: E712
    provider = result.scalars().first()
    if provider is None:
        return None
    return LLMClient(base_url=provider.base_url, api_key=provider.api_key, model=provider.model)


async def _publish_material_event(db: AsyncSession, material: Material) -> None:
    await record_learning_event(
        db,
        event_type="material.imported",
        source="materials",
        subject=material.topic,
        payload={"material_id": material.id, "title": material.title, "source": material.source},
    )


@router.get("")
async def list_materials(favorite_only: bool = False, db: AsyncSession = Depends(get_db)):
    stmt = select(Material).order_by(Material.id.desc()).limit(100)
    if favorite_only:
        stmt = stmt.where(Material.favorite.is_(True))
    result = await db.execute(stmt)
    return {"materials": [material.to_dict() for material in result.scalars()]}


@router.post("/generate")
async def generate(body: MaterialGenerate, db: AsyncSession = Depends(get_db)):
    llm_client = await _get_llm_client(db)
    data = await generate_material(body.topic, llm_client)
    content_hash = hashlib.sha256(f"{body.topic}|{data['title']}".encode()).hexdigest()
    sources = data.get("sources") or []
    source_url = sources[0].get("url", "") if sources else ""
    material = Material(content_hash=content_hash, title=data["title"], content=data["content"], source="generated", source_url=source_url, topic=body.topic)
    db.add(material)
    await db.commit()
    await db.refresh(material)
    index_document(str(material.id), material.title, material.content, material.topic)
    await _publish_material_event(db, material)
    if llm_client is not None:
        try:
            await record_usage(db, feature="生成资料", provider="llm", model=llm_client.model)
        except Exception:  # noqa: BLE001
            logger.exception("material usage record failed")
    await db.commit()
    return {"material": material.to_dict(), "sources": sources}


@router.post("/import")
async def import_material(body: MaterialImport, db: AsyncSession = Depends(get_db)):
    content_hash = hashlib.sha256(body.content.strip().encode()).hexdigest()
    duplicate = (await db.execute(select(Material).where(Material.content_hash == content_hash))).scalars().first()
    if duplicate is not None:
        return {"material": duplicate.to_dict(), "deduplicated": True}
    material = Material(content_hash=content_hash, title=body.title, content=body.content, source="imported", topic=body.topic or "")
    db.add(material)
    await db.commit()
    await db.refresh(material)
    index_document(str(material.id), material.title, material.content, material.topic)
    await _publish_material_event(db, material)
    await db.commit()
    return {"material": material.to_dict(), "deduplicated": False}


@router.post("/upload")
async def upload_material(file: UploadFile = File(...), topic: str | None = None, db: AsyncSession = Depends(get_db)):
    uploaded = await import_upload_as_material(file, topic=topic or "", db=db)
    await _publish_material_event(db, uploaded.material)
    await db.commit()
    return {"material": uploaded.material.to_dict(), "deduplicated": uploaded.deduplicated, "original": uploaded.original, "chars": uploaded.chars}


@router.get("/search")
async def search_materials(q: str, topic: str | None = None, k: int = 5):
    return {"results": search(q, k=k, topic=topic)}


@router.post("/{material_id}/feedback")
async def feedback(material_id: int, body: MaterialFeedback, db: AsyncSession = Depends(get_db)):
    material = await db.get(Material, material_id)
    if material is None:
        raise NotFoundError("资料不存在")
    if not body.correct:
        delete_document(str(material.id))
        material.content = material.content + "\n\n[已标记错误]"
        await db.commit()
        return {"ok": True, "removed_from_index": True}
    return {"ok": True, "removed_from_index": False}


@router.post("/{material_id}/favorite")
async def set_favorite(material_id: int, body: MaterialFavorite, db: AsyncSession = Depends(get_db)):
    material = await db.get(Material, material_id)
    if material is None:
        raise NotFoundError("资料不存在")
    material.favorite = body.favorite
    await db.commit()
    await db.refresh(material)
    return material.to_dict()

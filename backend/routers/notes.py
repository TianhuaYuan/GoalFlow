"""随手记（/api/notes）：随时记一条 → 进知识库（Obsidian 输入侧）。"""

from __future__ import annotations

import hashlib

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from models.material import Material
from schemas.note import NoteCreate
from services.rag.index import index_document

router = APIRouter(prefix="/notes")


@router.post("")
async def create_note(body: NoteCreate, db: AsyncSession = Depends(get_db)):
    """随手记：内容直接进知识库并向量索引。"""
    content_hash = hashlib.sha256(body.content.strip().encode()).hexdigest()
    dup = (await db.execute(select(Material).where(Material.content_hash == content_hash))).scalars().first()
    if dup is not None:
        return {"note": dup.to_dict(), "deduplicated": True}

    note = Material(
        content_hash=content_hash,
        title=body.title or body.content[:28],
        content=body.content,
        source="imported",
        topic="随手记",
    )
    db.add(note)
    await db.commit()
    await db.refresh(note)

    index_document(str(note.id), note.title, note.content, "随手记")
    return {"note": note.to_dict(), "deduplicated": False}


@router.get("")
async def list_notes(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Material).where(Material.topic == "随手记").order_by(Material.id.desc()).limit(50)
    )
    return {"notes": [m.to_dict() for m in result.scalars()]}

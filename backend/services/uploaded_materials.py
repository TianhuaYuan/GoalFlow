from __future__ import annotations

import hashlib
import io
from uuid import uuid4
from dataclasses import dataclass
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.exceptions import AppError
from models.material import Material
from services.rag.index import index_document


@dataclass(frozen=True)
class UploadedMaterial:
    material: Material
    deduplicated: bool
    original: str
    chars: int


def _extract_content(raw: bytes, filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        if not raw.startswith(b"%PDF"):
            raise AppError("File content does not match PDF", status_code=400, error_code="mime_mismatch")
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(raw))
            return "\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception as exc:  # noqa: BLE001
            raise AppError(f"PDF parse failed: {exc}", status_code=400, error_code="pdf_parse_failed")
    if suffix in (".txt", ".md"):
        if b"\x00" in raw:
            raise AppError("Text file contains binary content", status_code=400, error_code="mime_mismatch")
        return raw.decode("utf-8", errors="replace")
    raise AppError(f"Unsupported file type: {suffix or 'none'}", status_code=400, error_code="unsupported_type")


async def import_upload_as_material(
    file: UploadFile,
    *,
    topic: str,
    db: AsyncSession,
) -> UploadedMaterial:
    raw = await file.read()
    if len(raw) > settings.max_upload_bytes:
        raise AppError("File exceeds upload limit", status_code=413, error_code="file_too_large")

    filename = file.filename or "untitled"
    content = _extract_content(raw, filename)
    if len(content.strip()) < 10:
        raise AppError("File has no usable text", status_code=400, error_code="empty_content")

    content_hash = hashlib.sha256(content.strip().encode()).hexdigest()
    duplicate = (
        await db.execute(select(Material).where(Material.content_hash == content_hash))
    ).scalars().first()
    if duplicate is not None:
        return UploadedMaterial(duplicate, True, filename, len(content))

    # 仅新内容写盘（避免重复上传产生孤儿文件）
    uploads = settings.data_dir / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    safe_filename = f"{uuid4().hex}{Path(filename).suffix.lower()}"
    (uploads / safe_filename).write_bytes(raw)

    material = Material(
        content_hash=content_hash,
        title=Path(filename).stem or "Untitled",
        content=content,
        source="imported",
        topic=topic,
    )
    db.add(material)
    await db.commit()
    await db.refresh(material)
    index_document(str(material.id), material.title, material.content, material.topic)
    return UploadedMaterial(material, False, safe_filename, len(content))

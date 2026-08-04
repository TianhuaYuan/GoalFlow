"""知识库向量索引（ChromaDB 本地持久化，数据不出机器）。

借鉴 obsidian-knowledge-agent 的 ingest 概念：原始资料 → 结构化入库 → 可检索。
本地默认 ONNX embedding（all-MiniLM-L6-v2，首次运行自动下载模型到本地）。
"""

from __future__ import annotations

import logging

import chromadb
from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

from core.config import settings

logger = logging.getLogger(__name__)

_ef = ONNXMiniLM_L6_V2()
_client: chromadb.ClientAPI | None = None


def get_collection():
    global _client
    if _client is None:
        path = settings.data_dir / "knowledge" / "index"
        path.mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(path=str(path))
    return _client.get_or_create_collection(
        "knowledge", metadata={"hnsw:space": "cosine"}, embedding_function=_ef
    )


def index_document(doc_id: str, title: str, content: str, topic: str) -> None:
    """把资料写入向量库。doc_id 唯一（material id），重复调用为 upsert。"""
    if not content.strip():
        return
    col = get_collection()
    col.upsert(
        ids=[doc_id],
        documents=[content],
        metadatas=[{"title": title, "topic": topic, "source": "knowledge"}],
    )
    logger.info("已索引资料: %s (%s)", title, topic)


def search(query: str, k: int = 5, topic: str | None = None) -> list[dict]:
    """向量检索：query 语义最相近的资料片段。"""
    col = get_collection()
    where = {"topic": topic} if topic else None
    try:
        res = col.query(query_texts=[query], n_results=k, where=where)
    except Exception as e:  # noqa: BLE001
        logger.warning("知识库检索失败: %s", e)
        return []
    out: list[dict] = []
    ids = (res.get("ids") or [[]])[0]
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    dists = (res.get("distances") or [[]])[0]
    for i, doc_id in enumerate(ids or []):
        meta = metas[i] or {}
        out.append(
            {
                "id": doc_id,
                "content": (docs[i] or "")[:500],
                "title": meta.get("title", ""),
                "topic": meta.get("topic", ""),
                "score": round(1 - dists[i], 3) if dists and dists[i] is not None else 0,
            }
        )
    return out


def delete_document(doc_id: str) -> None:
    get_collection().delete(ids=[doc_id])

"""Vault Worker — Obsidian 知识库导出（确定性）。

外壳：调用 `obsidian_exporter.generate_vault`（三区分离 raw/curated + 导航链）。
纯确定性文件系统副作用，不调 LLM。
"""
from services.agent.workers.base import BaseWorker
from services.obsidian_exporter import generate_vault


class VaultWorker(BaseWorker):
    role = "vault"
    system_prompt = "你是 Obsidian 知识库导出器：把掌握度/主题/盲点/资料整理成结构化 Markdown 库。"

    async def _execute(self, db, context: dict, events: list[dict]) -> dict:
        tier = context.get("tier", "full")
        self._emit(events, f"生成 Obsidian 库（tier={tier}）", pct=20)
        vault_path = await generate_vault(db, tier)
        md_files = [p for p in vault_path.rglob("*.md")] if vault_path.exists() else []
        self._emit(events, f"导出完成，{len(md_files)} 个 md 文件", pct=100)
        return {
            "vault_path": str(vault_path),
            "tier": tier,
            "count": len(md_files),
        }

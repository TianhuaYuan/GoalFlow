"""Obsidian 库生成（借鉴 obsidian-knowledge-agent 的约定）。

- frontmatter：tags 数组格式 + created ISO 日期
- 双链：[[主题名]]，MOC 索引全部主题
- 输出：{data_dir}/vault/（MOC.md + notes/ + blindspots.md + mastery.md）
"""

from __future__ import annotations

import logging
import shutil
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from models.blindspot import BlindspotProfile
from models.skill import SkillGraphEdge, SkillTopic

logger = logging.getLogger(__name__)


def _frontmatter(tags: list[str]) -> str:
    today = date.today().isoformat()
    return f"---\ntags: [{', '.join(tags)}]\ncreated: {today}\n---\n\n"


def _safe_filename(name: str) -> str:
    return "".join(c if c.isalnum() or c in "_- " else "_" for c in name).strip() or "topic"


async def generate_vault(db: AsyncSession) -> Path:
    """生成 Obsidian 库到 vault/ 目录（先清空重建）。"""
    vault = settings.data_dir / "vault"
    shutil.rmtree(vault, ignore_errors=True)
    vault.mkdir(parents=True, exist_ok=True)
    (vault / "notes").mkdir(exist_ok=True)

    topics = (await db.execute(select(SkillTopic).order_by(SkillTopic.name))).scalars().all()
    edges = (await db.execute(select(SkillGraphEdge))).scalars().all()
    blindspots = (await db.execute(select(BlindspotProfile))).scalars().all()

    # ── MOC 索引 ──
    moc = ["# 🗺 学习地图 MOC", ""]
    for t in topics:
        mastery = f"（{int(t.current_mastery * 100)}%）" if t.current_mastery else ""
        moc.append(f"- [[{t.name}]] {mastery}")
    if not topics:
        moc.append("_还没有主题，先去学习并答题吧。_")
    moc.append("")
    moc.append("## 盲区")
    for b in blindspots:
        moc.append(f"- [[{b.title}]]")
    (vault / "MOC.md").write_text("\n".join(moc), encoding="utf-8")

    # ── 主题笔记 ──
    neighbor_map: dict[str, list[str]] = {}
    for e in edges:
        neighbor_map.setdefault(e.source, []).append(e.target)
        neighbor_map.setdefault(e.target, []).append(e.source)

    for t in topics:
        neighbors = [n for n in neighbor_map.get(t.name, []) if n != t.name][:6]
        body = [f"# {t.name}", "", f"- 掌握度：{int(t.current_mastery * 100)}%", f"- 状态：{t.status}"]
        if t.adjust_reason:
            body += ["", "## 调整记录", t.adjust_reason]
        if neighbors:
            body += ["", "## 相关概念"] + [f"- [[{n}]]" for n in neighbors]
        (vault / "notes" / f"{_safe_filename(t.name)}.md").write_text(
            _frontmatter([t.status]) + "\n".join(body) + "\n", encoding="utf-8"
        )

    # ── 盲区笔记 ──
    if blindspots:
        b_body = ["# 认知盲区", ""]
        for b in blindspots:
            b_body += [f"## {b.title}", b.description, f"- 严重度：{b.severity} · 状态：{b.status}"]
            if b.evidence:
                b_body += ["证据："]
                for e in b.evidence[:5]:
                    b_body.append(f"- {e.get('topic', '')}: {e.get('question', e.get('reason', ''))[:80]}")
            b_body.append("")
        (vault / "blindspots.md").write_text(
            _frontmatter(["blindspot"]) + "\n".join(b_body) + "\n", encoding="utf-8"
        )

    # ── 掌握度总览 ──
    m_body = ["# 掌握度总览", ""]
    for t in topics:
        m_body.append(f"- {t.name}: {int(t.current_mastery * 100)}%（{t.status}）")
    (vault / "mastery.md").write_text(_frontmatter(["mastery"]) + "\n".join(m_body) + "\n", encoding="utf-8")

    logger.info("Obsidian 库已生成：%s", vault)
    return vault

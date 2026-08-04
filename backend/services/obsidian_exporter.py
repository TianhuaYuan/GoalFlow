"""Obsidian 库生成（借鉴 obsidian-knowledge-agent 的约定）。

- frontmatter：tags 数组格式 + created ISO 日期
- 双链：[[主题名]]，MOC 索引全部主题
- 导航链：主题笔记按名称排序，footer 写 `← prev · next →`
- 分单元：notes/_index.md 按首字母分组（MOC 式单元索引）
- 分档：full（默认，rmtree 全量重建）/ small（增量，不删 vault 目录）/ capture（轻量快照）
- 三区分离（借鉴 obsidian-knowledge-agent 的 ingestion-workflow + 约定）：
  - raw/：用户原始材料（引用或占位，未整理）
  - curated/：整理后的主题笔记（只读 + curated 的目录标记/索引）
  - _index.md：库级索引（三区导航）
  git diff 审批暂只落地目录结构三区，审批环节留多 Agent 阶段（见 docs/vendor-deep-dive §二）。
- 输出：{data_dir}/vault/（_index.md + MOC.md + notes/ + notes/_index.md + raw/ + curated/ + blindspots.md + mastery.md）
"""

from __future__ import annotations

import logging
import shutil
from collections import defaultdict
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from models.blindspot import BlindspotProfile
from models.material import Material
from models.skill import SkillGraphEdge, SkillTopic

logger = logging.getLogger(__name__)

TIERS = ("full", "small", "capture")


def _frontmatter(tags: list[str]) -> str:
    today = date.today().isoformat()
    return f"---\ntags: [{', '.join(tags)}]\ncreated: {today}\n---\n\n"


def _safe_filename(name: str) -> str:
    return "".join(c if c.isalnum() or c in "_- " else "_" for c in name).strip() or "topic"


def _bucket(name: str) -> str:
    """分单元桶：按首字符（字母大写，非字母归 #）。"""
    first = (name or "")[0]
    return first.upper() if first.isalnum() else "#"


def _nav_footer(name: str, topics: list[SkillTopic]) -> str:
    """prev/next 导航链（借鉴 obsidian-knowledge-agent：`← prev · next →`）。

    首主题只链向后，末主题只链向前；按当前全量列表顺序取相邻，重复导出幂等。
    """
    names = [t.name for t in topics if t.name]
    try:
        idx = names.index(name)
    except ValueError:
        return ""
    links = []
    if idx > 0:
        links.append(f"← [[{names[idx - 1]}]]")
    if idx < len(names) - 1:
        links.append(f"[[{names[idx + 1]}]] →")
    return " · ".join(links)


def _remove_if_exists(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("无法删除旧文件：%s", path)


def _prune_orphan_notes(notes_dir: Path, topic_names: set[str]) -> None:
    """增量更新时清理已失效的主题笔记，避免孤儿文件/链接。"""
    valid = {_safe_filename(n) for n in topic_names}
    for f in notes_dir.glob("*.md"):
        if f.name == "_index.md" or f.stem in valid:
            continue
        _remove_if_exists(f)


def _prune_raw_notes(raw_dir: Path, material_ids: set[int]) -> None:
    """增量更新时清理已失效的原始材料笔记（material 被删除则移除引用）。"""
    valid = {f"material-{mid}" for mid in material_ids}
    for f in raw_dir.glob("*.md"):
        if f.name == "_index.md" or f.stem in valid:
            continue
        _remove_if_exists(f)


def _write_moc(vault: Path, topics: list[SkillTopic], blindspots: list[BlindspotProfile]) -> None:
    moc = ["# 🗺 学习地图 MOC", "", "> 全部主题见 [[notes/_index|主题索引]]", ""]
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


def _write_notes_index(vault: Path, topics: list[SkillTopic]) -> None:
    """notes/_index.md：按首字母分单元的主题索引（MOC 式）。"""
    units: dict[str, list[str]] = defaultdict(list)
    for t in topics:
        if t.name:
            units[_bucket(t.name)].append(t.name)
    lines = ["# 主题索引", ""]
    if not topics:
        lines += ["_还没有主题，先去学习并答题吧。_", ""]
    for bucket in sorted(units):
        lines += [f"## {bucket}", ""]
        lines += [f"- [[{name}]]" for name in units[bucket]]
        lines.append("")
    (vault / "notes" / "_index.md").write_text(
        _frontmatter(["index", "topic"]) + "\n".join(lines), encoding="utf-8"
    )


def _write_topic_note(
    notes_dir: Path,
    t: SkillTopic,
    neighbor_map: dict[str, list[str]],
    topics: list[SkillTopic],
    with_nav: bool,
) -> None:
    neighbors = [n for n in neighbor_map.get(t.name, []) if n != t.name][:6]
    body = [f"# {t.name}", "", f"- 掌握度：{int(t.current_mastery * 100)}%", f"- 状态：{t.status}"]
    if t.adjust_reason:
        body += ["", "## 调整记录", t.adjust_reason]
    if neighbors:
        body += ["", "## 相关概念"] + [f"- [[{n}]]" for n in neighbors]
    if with_nav:
        nav = _nav_footer(t.name, topics)
        if nav:
            body += ["", "---", "", nav]
    (notes_dir / f"{_safe_filename(t.name)}.md").write_text(
        _frontmatter([t.status]) + "\n".join(body) + "\n", encoding="utf-8"
    )


def _write_blindspots(vault: Path, blindspots: list[BlindspotProfile]) -> None:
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


def _write_mastery(vault: Path, topics: list[SkillTopic]) -> None:
    m_body = ["# 掌握度总览", ""]
    for t in topics:
        m_body.append(f"- {t.name}: {int(t.current_mastery * 100)}%（{t.status}）")
    (vault / "mastery.md").write_text(_frontmatter(["mastery"]) + "\n".join(m_body) + "\n", encoding="utf-8")


def _write_raw_material_note(raw_dir: Path, m: Material, topic_names: set[str]) -> None:
    """raw/ 原始区：用户原始材料引用（未整理）。"""
    title = (m.title or "").strip() or (m.content or "")[:28]
    topic = (m.topic or "").strip()
    snippet = (m.content or "").strip().replace("\n", " ")[:200]
    lines = [f"# {title}", "", f"- 主题：{topic or '未分类'}"]
    if m.source_url:
        lines.append(f"- 来源：{m.source_url}")
    lines += ["", "## 对应整理笔记"]
    if topic and topic in topic_names:
        lines.append(f"- [[{topic}|{topic}（curated/notes）]]")
    else:
        lines.append("_暂无对应整理笔记_")
    if snippet:
        lines += ["", "## 原文截取", "", snippet]
    (raw_dir / f"material-{m.id}.md").write_text(
        _frontmatter(["raw", "material"]) + "\n".join(lines) + "\n", encoding="utf-8"
    )


def _write_raw_index(vault: Path, materials: list[Material]) -> None:
    """raw/_index.md：原始区索引（用户原始材料引用或占位）。"""
    lines = [
        "# 原始区 raw",
        "",
        "> 用户原始材料（未整理）。整理后的主题笔记见 [[curated/_index|curated/]]。",
        "",
    ]
    if not materials:
        lines.append("_暂无用户原始材料（导入或随手记）。_")
    else:
        for m in materials:
            title = (m.title or "").strip() or (m.content or "")[:28]
            lines.append(f"- [[material-{m.id}|{title}]]（{m.topic or '未分类'}）")
    (vault / "raw" / "_index.md").write_text(
        _frontmatter(["index", "raw"]) + "\n".join(lines) + "\n", encoding="utf-8"
    )


def _write_curated_index(vault: Path, topics: list[SkillTopic], has_blindspots: bool) -> None:
    """curated/_index.md：整理区索引（只读 + curated，指向整理后的主题笔记）。"""
    lines = [
        "# 整理区 curated",
        "",
        "> 整理后的主题笔记（只读 + curated）。原始材料见 [[raw/_index|raw/]]。",
        "",
        "## 主题笔记",
        "- [[notes/_index|主题索引]]",
    ]
    for t in topics:
        if t.name:
            lines.append(f"- [[{t.name}]]")
    if not topics:
        lines.append("_还没有主题，先去学习并答题吧。_")
    lines += ["", "## 总览", "- [[MOC|学习地图 MOC]]", "- [[mastery|掌握度总览]]"]
    if has_blindspots:
        lines.append("- [[blindspots|认知盲区]]")
    (vault / "curated" / "_index.md").write_text(
        _frontmatter(["index", "curated"]) + "\n".join(lines) + "\n", encoding="utf-8"
    )


def _write_vault_index(vault: Path, has_blindspots: bool) -> None:
    """库级 _index.md：三区分离导航（raw/ 原始 + curated/ 整理 + 索引）。"""
    lines = [
        "# Cortex 知识库",
        "",
        "> 三区分离（借鉴 obsidian-knowledge-agent）",
        "> - **raw/** —— 用户原始材料（未整理，引用或占位）",
        "> - **curated/** —— 整理后的主题笔记（只读 + curated）",
        "> - 根目录 —— 学习地图 / 掌握度 / 盲区（跨区导航）",
        "",
        "## 分区",
        "- [[notes/_index|主题笔记]]",
        "- [[curated/_index|curated 整理区]]",
        "- [[raw/_index|raw 原始区]]",
        "",
        "## 入口",
        "- [[MOC|学习地图 MOC]]",
        "- [[mastery|掌握度总览]]",
    ]
    if has_blindspots:
        lines.append("- [[blindspots|认知盲区]]")
    (vault / "_index.md").write_text(
        _frontmatter(["index"]) + "\n".join(lines) + "\n", encoding="utf-8"
    )


async def generate_vault(db: AsyncSession, tier: str = "full") -> Path:
    """生成 Obsidian 库到 vault/ 目录。

    tier：
      - full：   全量重建（rmtree 后完整生成，默认，含导航链 + notes/_index.md）
      - small：  增量更新（不删 vault 目录，覆盖重写生成文件 + 清理失效主题/原始材料笔记）
      - capture：轻量快照（仅 MOC / 掌握度 / 主题笔记，无导航链与分单元索引）

    三区分离（借鉴 obsidian-knowledge-agent）：raw/ 原始区 + curated/ 整理区 + 库级 _index.md，
    只影响输出目录布局；git diff 审批环节留多 Agent 阶段。
    """
    tier = tier if tier in TIERS else "full"
    full = tier == "full"
    vault = settings.data_dir / "vault"
    if full:
        shutil.rmtree(vault, ignore_errors=True)
    vault.mkdir(parents=True, exist_ok=True)
    (vault / "notes").mkdir(exist_ok=True)
    (vault / "raw").mkdir(exist_ok=True)
    (vault / "curated").mkdir(exist_ok=True)

    topics = list((await db.execute(select(SkillTopic).order_by(SkillTopic.name))).scalars().all())
    edges = (await db.execute(select(SkillGraphEdge))).scalars().all()
    blindspots = (await db.execute(select(BlindspotProfile))).scalars().all()
    materials = (
        await db.execute(select(Material).where(Material.source == "imported").order_by(Material.id.desc()))
    ).scalars().all()

    neighbor_map: dict[str, list[str]] = {}
    for e in edges:
        neighbor_map.setdefault(e.source, []).append(e.target)
        neighbor_map.setdefault(e.target, []).append(e.source)

    if not full:
        _prune_orphan_notes(vault / "notes", {t.name for t in topics})
        _prune_raw_notes(vault / "raw", {m.id for m in materials})

    _write_moc(vault, topics, blindspots)
    _write_mastery(vault, topics)
    has_blindspots = bool(blindspots)
    if has_blindspots:
        _write_blindspots(vault, blindspots)
    else:
        _remove_if_exists(vault / "blindspots.md")

    with_nav = tier != "capture"
    for t in topics:
        _write_topic_note(vault / "notes", t, neighbor_map, topics, with_nav=with_nav)
    if with_nav:
        _write_notes_index(vault, topics)
    else:
        _remove_if_exists(vault / "notes" / "_index.md")

    # 三区分离：raw/ 原始区（用户原始材料引用）+ curated/ 整理区（目录标记/索引）+ 库级索引
    topic_names = {t.name for t in topics}
    for m in materials:
        _write_raw_material_note(vault / "raw", m, topic_names)
    _write_raw_index(vault, materials)
    _write_curated_index(vault, topics, has_blindspots)
    _write_vault_index(vault, has_blindspots)

    logger.info("Obsidian 库已生成（tier=%s）：%s", tier, vault)
    return vault

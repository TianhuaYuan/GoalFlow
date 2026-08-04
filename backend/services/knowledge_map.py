"""知识库归图谱：导入资料 → 能力图谱节点覆盖识别 + 画像融合找缺口。

M5 知识库双通道（核心差异化）：
  导入 Obsidian/PDF/笔记 → 向量索引（services/rag/index.py）→ 归到能力图谱节点
  → 画像融合找缺口。
本模块负责"归到能力图谱节点 + 画像融合"这两段（确定性映射，不依赖 LLM）：
  ① map_materials_to_topics：资料按 topic 归属能力图谱节点（SkillTopic），
     记录覆盖情况（含未匹配到图谱节点的资料清单）。
  ② compute_knowledge_gaps：知识库覆盖 vs 薄弱主题对比，输出两类缺口：
     - covered_low_mastery    知识库已覆盖但掌握度低（资料已就绪，执行/内化不足）
     - uncovered_low_mastery  掌握度低且知识库未覆盖（缺该主题学习资料）
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.material import Material
from models.skill import SkillTopic
from services.adaptive import WEAK_THRESHOLD

# 掌握度低判定阈值：与 M4 自适应弱项分界线一致（score < 0.6）
LOW_MASTERY_THRESHOLD = WEAK_THRESHOLD


def normalize_topic(name: str) -> str:
    """主题归一化（去空白 + 大小写不敏感），供确定性匹配。"""
    return (name or "").strip().lower()


def _is_low_mastery(topic: SkillTopic) -> bool:
    """薄弱主题：status=weak（判卷判定）或已积累低掌握度（0 < mastery < 0.6）。

    mastery=0 且从未作答的"未开始"主题不算薄弱缺口（避免噪音）。
    """
    if topic.status == "weak":
        return True
    mastery = topic.current_mastery or 0.0
    return 0.0 < mastery < LOW_MASTERY_THRESHOLD


async def map_materials_to_topics(db: AsyncSession) -> dict:
    """资料 → 能力图谱节点覆盖映射（确定性 topic 匹配，大小写不敏感）。

    Returns:
        {
          "coverage": {图谱节点名: {"materials": [material_id], "count": n}},
          "unmapped": [{id, title, topic, source}],  # 未匹配到图谱节点的资料
          "stats": {graph_nodes, materials, covered_nodes, unmapped_materials},
        }
    """
    topics = (await db.execute(select(SkillTopic))).scalars().all()
    name_lookup = {normalize_topic(t.name): t for t in topics}

    materials = (await db.execute(select(Material).order_by(Material.id))).scalars().all()

    coverage: dict[str, dict] = {}
    unmapped: list[dict] = []
    for m in materials:
        node = name_lookup.get(normalize_topic(m.topic))
        if node is None:
            unmapped.append(
                {"id": m.id, "title": m.title, "topic": m.topic, "source": m.source}
            )
            continue
        entry = coverage.setdefault(node.name, {"materials": [], "count": 0})
        entry["materials"].append(m.id)
        entry["count"] += 1

    return {
        "coverage": coverage,
        "unmapped": unmapped,
        "stats": {
            "graph_nodes": len(topics),
            "materials": len(materials),
            "covered_nodes": len(coverage),
            "unmapped_materials": len(unmapped),
        },
    }


async def compute_knowledge_gaps(db: AsyncSession) -> dict:
    """画像融合找缺口：知识库覆盖 vs 薄弱主题对比。

    Returns:
        {
          "coverage": [{topic, mastery, status, covered, material_count}, ...],
          "gaps": {
            "covered_low_mastery":   [{topic, mastery, status, material_count, reason, suggestion}],
            "uncovered_low_mastery": [{topic, mastery, status, reason, suggestion}],
          },
          "unmapped_materials": [...],
          "stats": {graph_nodes, materials, covered_topics, weak_topics},
        }
    """
    mapped = await map_materials_to_topics(db)
    topics = (await db.execute(select(SkillTopic).order_by(SkillTopic.name))).scalars().all()

    coverage_rows: list[dict] = []
    gaps_covered: list[dict] = []
    gaps_uncovered: list[dict] = []

    for t in topics:
        entry = mapped["coverage"].get(t.name, {"materials": [], "count": 0})
        covered = entry["count"] > 0
        low = _is_low_mastery(t)
        row = {
            "topic": t.name,
            "mastery": round(t.current_mastery or 0.0, 3),
            "status": t.status,
            "covered": covered,
            "material_count": entry["count"],
        }
        coverage_rows.append(row)
        if not low:
            continue
        if covered:
            gaps_covered.append(
                {
                    **row,
                    "reason": "知识库已覆盖但掌握度低（资料已就绪，执行/内化不足）",
                    "suggestion": f"学习已有资料并做费曼讲回去，把「{t.name}」掌握度提上来",
                }
            )
        else:
            gaps_uncovered.append(
                {
                    **row,
                    "reason": "掌握度低且知识库未覆盖（缺该主题的学习资料）",
                    "suggestion": f"为「{t.name}」导入笔记/PDF 或生成学习资料",
                }
            )

    gaps_covered.sort(key=lambda g: g["mastery"])
    gaps_uncovered.sort(key=lambda g: g["mastery"])

    return {
        "coverage": coverage_rows,
        "gaps": {
            "covered_low_mastery": gaps_covered,
            "uncovered_low_mastery": gaps_uncovered,
        },
        "unmapped_materials": mapped["unmapped"],
        "stats": {
            "graph_nodes": mapped["stats"]["graph_nodes"],
            "materials": mapped["stats"]["materials"],
            "covered_topics": sum(1 for r in coverage_rows if r["covered"]),
            "weak_topics": len(gaps_covered) + len(gaps_uncovered),
        },
    }

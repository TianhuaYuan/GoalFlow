"""认知模式 MRI（Cortex 核心差异化，自研）。

跨概念聚类系统性错误 → 费曼 7 类缺口标签（借鉴 feynman-skill 的
7 类缺口分类，作为盲区画像的底层标签体系）→ blindspot_profiles。

流程：
1. 收集全部答错记录（score < 0.6）
2. 有 LLM：为每条错误标注 7 类缺口之一（带证据），按类别聚合
3. 无 LLM：按 topic 聚合的确定性 fallback
4. 更新/创建 BlindspotProfile
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.blindspot import BlindspotProfile
from models.quiz import QuizAttempt, QuizQuestion
from services.llm.client import LLMClient

logger = logging.getLogger(__name__)

# 费曼 7 类缺口（feynman-skill 体系）
GAP_CATEGORIES: list[dict] = [
    {"key": "factual_error", "label": "事实错误", "desc": "对基本事实/概念表述有误"},
    {"key": "jargon_dodge", "label": "术语闪躲", "desc": "用术语堆砌绕开真正的理解"},
    {"key": "causal_gap", "label": "因果断层", "desc": "知道怎么做，说不清为什么"},
    {"key": "mechanism_blackbox", "label": "机制黑箱", "desc": "只知表象，不知内部机制"},
    {"key": "boundary_blur", "label": "边界模糊", "desc": "分不清适用边界与前提条件"},
    {"key": "broken_analogy", "label": "类比破裂", "desc": "用错误的类比理解概念"},
    {"key": "edge_case_blind", "label": "边界情形盲区", "desc": "忽略边界条件、异常与极限情形"},
]

_GAP_KEYS = [g["key"] for g in GAP_CATEGORIES]

_MRI_PROMPT = """分析学习者答错的这道题，判断暴露的认知缺口属于哪一类。
只输出 JSON，不要解释：
{{"gap_type": "候选之一", "reason": "一句话理由", "evidence": "题面或答案中的具体证据"}}

候选 gap_type（必须选一个）：
{category_list}

题目：{question}
标准答案：{answer}
用户答案：{user_answer}
"""


@dataclass
class GappedAttempt:
    attempt: QuizAttempt
    question: QuizQuestion
    gap_key: str
    reason: str = ""


async def _classify_attempt(
    attempt: QuizAttempt,
    question: QuizQuestion,
    llm_client: LLMClient | None,
) -> GappedAttempt:
    """给一条错误作答标注缺口类别。无 LLM 时确定性 fallback。"""
    if llm_client is not None:
        cat_list = " / ".join(_GAP_KEYS)
        prompt = _MRI_PROMPT.format(
            category_list=cat_list,
            question=question.question[:800],
            answer=question.answer[:500],
            user_answer=attempt.user_answer[:500],
        )
        try:
            content, _ = await llm_client.chat(
                [
                    {"role": "system", "content": "你是结构化 JSON 输出器，只输出 JSON。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0,
            )
            data = json.loads(_extract_json(content))
            gap = data.get("gap_type")
            if gap in _GAP_KEYS:
                return GappedAttempt(attempt, question, gap, data.get("reason", ""))
        except Exception as e:  # noqa: BLE001
            logger.warning("MRI 分类失败: %s", e)

    # 确定性 fallback：机制黑箱（通用归因）
    return GappedAttempt(attempt, question, "mechanism_blackbox", "概念掌握不足")


def _extract_json(text: str) -> str:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("未找到 JSON")
    return text[start : end + 1]


async def _collect_classified(
    db: AsyncSession,
    llm_client: LLMClient | None,
    *,
    parallel: bool,
) -> list[GappedAttempt]:
    """收集错误作答并逐条分类（run_mri / run_mri_parallel 共享步骤 1-3）。

    `parallel=True` 用 asyncio.gather 并发分类——`_classify_attempt` 只读不入库，
    并发安全；真正落库在 `_persist_profiles`。
    """
    # 1. 收集错误作答（score < 0.6）
    attempts_result = await db.execute(
        select(QuizAttempt).where(QuizAttempt.score < 0.6).order_by(QuizAttempt.id)
    )
    attempts = attempts_result.scalars().all()
    if not attempts:
        return []

    # 2. 关联题目
    qids = {a.question_id for a in attempts}
    questions = (
        (await db.execute(select(QuizQuestion).where(QuizQuestion.id.in_(qids)))).scalars().all()
    )
    qmap = {q.id: q for q in questions}

    pairs = [(a, q) for a in attempts if (q := qmap.get(a.question_id)) is not None]
    if parallel:
        return list(
            await asyncio.gather(
                *(_classify_attempt(a, q, llm_client) for a, q in pairs)
            )
        )
    return [await _classify_attempt(a, q, llm_client) for a, q in pairs]


async def _persist_profiles(
    db: AsyncSession, classified: list[GappedAttempt]
) -> list[dict]:
    """按缺口类别聚合 + 更新/创建盲区画像（run_mri / run_mri_parallel 共享步骤 4-5）。"""
    if not classified:
        return []

    # 4. 按缺口类别聚合
    grouped: dict[str, list[GappedAttempt]] = {}
    for item in classified:
        grouped.setdefault(item.gap_key, []).append(item)

    # 5. 更新/创建画像
    profiles: list[BlindspotProfile] = []
    existing = (await db.execute(select(BlindspotProfile))).scalars().all()
    existing_map = {p.pattern_type: p for p in existing}

    for gap_key, items in grouped.items():
        cat = next(g for g in GAP_CATEGORIES if g["key"] == gap_key)
        count = len(items)
        severity = 3 if count >= 3 else (2 if count == 2 else 1)
        evidence = [
            {
                "attempt_id": i.attempt.id,
                "topic": i.attempt.topic,
                "question": i.question.question[:120],
                "reason": i.reason,
            }
            for i in items[:8]
        ]

        profile = existing_map.get(gap_key)
        if profile is None:
            profile = BlindspotProfile(
                title=f"你总是{cat['label']}",
                pattern_type=gap_key,
                description=cat["desc"],
                evidence=evidence,
                severity=severity,
                status="open",
            )
            db.add(profile)
        else:
            # 已存在：合并证据、提升严重度、状态改 confirmed
            old_evidence = profile.evidence or []
            merged = old_evidence + evidence
            profile.evidence = merged[-12:]  # 保留最近 12 条
            profile.severity = min(3, max(profile.severity, severity))
            profile.status = "confirmed"
            profile.description = cat["desc"]
        profiles.append(profile)

    await db.commit()
    for p in profiles:
        await db.refresh(p)

    return [profile_to_dict(p) for p in profiles]


async def run_mri(db: AsyncSession, llm_client: LLMClient | None = None) -> list[dict]:
    """运行 MRI：聚合错误作答 → 更新盲区画像。返回画像列表。（分类顺序执行）"""
    classified = await _collect_classified(db, llm_client, parallel=False)
    return await _persist_profiles(db, classified)


async def run_mri_parallel(db: AsyncSession, llm_client: LLMClient | None = None) -> list[dict]:
    """run_mri 的并行版：分类阶段 asyncio.gather（分类只读无副作用，并发安全）。

    供 PatternMiner worker 使用；`run_mri` 保持顺序行为不动。
    """
    classified = await _collect_classified(db, llm_client, parallel=True)
    return await _persist_profiles(db, classified)


def profile_to_dict(p: BlindspotProfile) -> dict:
    return {
        "id": p.id,
        "title": p.title,
        "pattern_type": p.pattern_type,
        "description": p.description,
        "evidence": p.evidence or [],
        "severity": p.severity,
        "status": p.status,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


# ── 跨概念聚类关联（M5 核心差异化升级）──────────────────────────────
# 在逐条缺口分类（7 类，LLM 或 fallback）之上，由代码做跨概念聚类：
# 聚合"不同主题中反复出现的同类缺口" → 识别跨概念认知模式
# （哪个缺口模式在哪些主题反复出现）。纯确定性聚合，不新增 LLM 调用。


def cluster_cross_concept(classified: list[GappedAttempt]) -> list[dict]:
    """跨概念认知模式聚类：同一缺口类别在不同主题中反复出现。

    Args:
        classified: 逐条已分类的错误作答（run_mri 第 3 步产物）。
    Returns:
        按缺口类别聚类的模式簇列表，每项含主题簇 + 证据数 + 跨概念标记，
        按证据数降序。只含已有证据的类别。
    """
    return _cluster_gap_topic_records([(i.gap_key, i.attempt.topic) for i in classified])


async def compute_cross_concept_patterns(db: AsyncSession) -> list[dict]:
    """从盲区画像重算跨概念认知模式（画像融合）。

    盲区画像 evidence 已持久化逐条分类结果（pattern_type × topic），
    此处纯确定性聚类，不重新调用 LLM。
    """
    profiles = (await db.execute(select(BlindspotProfile))).scalars().all()
    records: list[tuple[str, str]] = []
    for p in profiles:
        for e in (p.evidence or []):
            if not isinstance(e, dict):
                continue
            topic = str(e.get("topic", "") or "").strip()
            if topic:
                records.append((p.pattern_type, topic))
    return _cluster_gap_topic_records(records)


def _cluster_gap_topic_records(records: list[tuple[str, str]]) -> list[dict]:
    """核心确定性聚类：gap_type × topic 记录 → 跨概念模式簇。

    - 同一 gap_type 聚合证据，按 topic 分组计数
    - cross_concept = 该缺口出现在 ≥2 个不同主题
    - severity：证据越多越严重（与 run_mri 严重度口径一致 1-3）
    """
    gap_topics: dict[str, dict[str, int]] = {}
    for gap_key, topic in records:
        topic = (topic or "").strip()
        if not topic:
            continue
        counts = gap_topics.setdefault(gap_key, {})
        counts[topic] = counts.get(topic, 0) + 1

    clusters: list[dict] = []
    for gap_key, topic_counts in gap_topics.items():
        cat = next((g for g in GAP_CATEGORIES if g["key"] == gap_key), None)
        ordered = sorted(topic_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        evidence_count = sum(topic_counts.values())
        topic_count = len(topic_counts)
        clusters.append(
            {
                "gap_type": gap_key,
                "label": cat["label"] if cat else gap_key,
                "description": cat["desc"] if cat else "",
                "topics": [t for t, _ in ordered],
                "topic_evidence_counts": {t: c for t, c in ordered},
                "topic_count": topic_count,
                "evidence_count": evidence_count,
                "cross_concept": topic_count >= 2,
                "severity": 3 if evidence_count >= 3 else (2 if evidence_count == 2 else 1),
            }
        )
    clusters.sort(key=lambda c: (-c["evidence_count"], -c["topic_count"], c["gap_type"]))
    return clusters

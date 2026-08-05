"""Meta-Coach 自我进化（Reflexion 三阶段：反思 → 自我批判 → 自我修正）。

借鉴 tutor-mcp 的设计：教学策略参数化 + 版本化（可回滚）+ 元认知循环。
- LLM 可用：**Reflexion 循环**——反思草稿 → 自我批判（对照画像/数据找矛盾遗漏）→
  自我修正（依批判重出策略），最多 REFLEXION_MAX_ROUNDS 轮，修正版才采纳；
- 无 LLM：规则演化（数据驱动的确定性策略调整）+ 确定性参数钳制（_clamp_policy）
- 落库 coach_policies：旧版本归档，新版本 active

三层记忆 → 学习者画像（借鉴 feynman-tutor references/note-management.md 的三层笔记结构）：
- protocols（对话协议）：仅用户明确提出的要求才可进入；观察到的不能算。
  本系统对应 Profile.style_preference（onboarding 时用户显式输入）。
- stable_patterns（稳定模式）：跨场景看得到的稳定模式，每条必须附 evidence
  （引用具体作答场景/作答记录）；升级规则：观察→稳定模式需
  ≥ EVIDENCE_THRESHOLD 条独立证据，且载入时剔除无证据条目（防编造画像）。
- observations（待看清的观察）：只记「场景+行为」，不命名不归类；
  永不从一次观察直接升级成画像。

evolve_policy 签名与返回结构保持兼容：画像以 additive 字段
「learner_profile」写入策略 content，既有参数键不变。
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.fsrs import FsrsCard
from models.policy import CoachPolicy
from models.profile import Profile
from models.quiz import QuizAttempt
from models.skill import SkillTopic
from services.llm.client import LLMClient

logger = logging.getLogger(__name__)

DEFAULT_POLICY = {
    "task_volume_per_day": 3,   # 每日任务量
    "review_frequency": 2,       # 每日复习次数
    "strengthen_multiplier": 1,  # 弱项任务加密倍率
    "quiz_per_week": 3,          # 每周自测次数
}

# 观察 → 稳定模式所需的最小独立证据数（feynman-tutor：≥N 条独立证据）
EVIDENCE_THRESHOLD = 2
# 学习者画像在策略 content 中的 additive 字段名
LEARNER_PROFILE_KEY = "learner_profile"
# Reflexion 循环轮数：每轮 = 1 反思草稿 + 1 自我批判/修正（Reflexion 三阶段）
REFLEXION_MAX_ROUNDS = 2
# 策略参数取值范围（确定性自我修正用：越界钳制）
_POLICY_RANGES = {
    "task_volume_per_day": (1, 6),
    "review_frequency": (1, 5),
    "strengthen_multiplier": (1, 3),
    "quiz_per_week": (1, 6),
}


def _clamp_policy(policy: dict) -> dict:
    """确定性自我修正：参数越界钳制 + 非法字段剔除。

    Reflexion 的 correction 兜底——LLM/规则输出越界（如任务量 0 或 999）
    一律钳回合理区间；仅保留四个策略参数键（learner_profile 由调用方补加）。
    """
    out: dict = {}
    for key, (lo, hi) in _POLICY_RANGES.items():
        v = policy.get(key)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out[key] = max(lo, min(hi, int(v)))
        else:
            out[key] = DEFAULT_POLICY[key]
    return out


def _extract_json(text: str) -> dict:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("未找到 JSON")
    return json.loads(text[start : end + 1])


def _empty_learner_profile() -> dict:
    """三层画像空结构（feynman-tutor note-management 的 learner-core 三层）。"""
    return {
        "protocols": [],        # 对话协议：仅用户明确提出的要求
        "stable_patterns": [],  # 稳定模式：每条含 pattern + evidence（附证据）
        "observations": [],     # 待看清的观察：只记 scene+behavior，不命名不归类
    }


def _norm_protocols(raw: list | None) -> list[dict]:
    """对话协议层规范化：仅保留显式条目（用户明确提出的要求）。"""
    out: list[dict] = []
    for p in raw or []:
        if isinstance(p, dict) and p.get("text"):
            out.append({"text": str(p["text"]), "source": str(p.get("source") or "user 明确提出")})
        elif isinstance(p, str) and p.strip():
            out.append({"text": p.strip(), "source": "user 明确提出"})
    return out


async def _load_learner_profile(db: AsyncSession, current: CoachPolicy | None) -> dict:
    """读取当前画像。

    规则（feynman-tutor note-management）：
    - protocols 层只保留用户明确提出的要求 → 本系统取 Profile.style_preference；
    - stable_patterns 层剔除无证据条目（编造画像 → 降级回观察层）；
    - observations 层只保留「场景+行为」完整的记录。
    """
    profile = _empty_learner_profile()
    if current is not None and isinstance(current.content, dict):
        stored = current.content.get(LEARNER_PROFILE_KEY) or {}
        profile["protocols"] = _norm_protocols(stored.get("protocols"))
        demoted: list[dict] = []
        stable: list[dict] = []
        for p in stored.get("stable_patterns") or []:
            if isinstance(p, dict) and p.get("evidence"):
                stable.append(p)
            else:
                # 无证据的「稳定模式」= 编造画像 → 降级回观察层待验证
                demoted.append(
                    {"scene": p.get("pattern") or "旧画像条目", "behavior": "无证据，降级待验证", "date": ""}
                )
        profile["stable_patterns"] = stable
        profile["observations"] = [
            o for o in (stored.get("observations") or [])
            if isinstance(o, dict) and o.get("scene") and o.get("behavior")
        ] + demoted
    # protocols 层：仅用户明确提出的要求 → onboarding 显式输入的风格偏好
    row = (await db.execute(select(Profile).order_by(Profile.id))).scalars().first()
    if row is not None and (row.style_preference or "").strip():
        pref = row.style_preference.strip()
        if pref not in [p["text"] for p in profile["protocols"]]:
            profile["protocols"].append({"text": pref, "source": "onboarding 显式输入（Profile.style_preference）"})
    return profile


def _build_observations(stats: dict) -> list[dict]:
    """从近期作答记录提炼「场景+行为」观察（不命名不归类，只记场景+行为）。"""
    obs: list[dict] = []
    for a in stats.get("recent_attempts") or []:
        topic = a.get("topic") or ""
        scene = f"主题「{topic}」测验作答 #{a.get('id')}" if topic else f"测验作答 #{a.get('id')}"
        behavior = "答错" if not a.get("is_correct") else "答对"
        obs.append(
            {
                "scene": scene,
                "behavior": behavior,
                "date": a.get("date") or "",
                "topic": topic,
                "evidence": {
                    "question_id": a.get("id"),
                    "score": a.get("score") or 0.0,
                    "is_correct": bool(a.get("is_correct")),
                    "feedback": (a.get("judge_feedback") or "")[:120],
                },
            }
        )
    return obs


def _behavior_label(behavior: str) -> str:
    return "答错（弱项信号）" if behavior == "答错" else "答对（掌握信号）"


def _merge_evidence(existing: list, new: list) -> list:
    """合并证据并按（场景+日期）去重。"""
    seen = {(e.get("scene"), e.get("date")) for e in existing}
    out = list(existing)
    for e in new:
        key = (e.get("scene"), e.get("date"))
        if key not in seen:
            out.append(e)
            seen.add(key)
    return out


def _merge_learner_profile(profile: dict, new_observations: list[dict]) -> int:
    """合并新观察并升级稳定模式。

    规则（feynman-tutor note-management）：
    - 观察层只记「场景+行为」，不命名不归类；
    - 同一「主题+行为」达到 ≥ EVIDENCE_THRESHOLD 条独立证据 → 升级为稳定模式（附证据）；
    - 已有同名稳定模式 → 追加证据（不设阈值，证据只会更强）；
    - 永不从一次观察直接升级成画像（防编造画像）。
    返回本次新增的观察数。
    """
    # 1) 去重合并新观察（同一场景同一行为只记一次）
    seen = {(o.get("scene"), o.get("behavior")) for o in profile["observations"]}
    added = 0
    for o in new_observations:
        key = (o.get("scene"), o.get("behavior"))
        if key not in seen:
            profile["observations"].append(o)
            seen.add(key)
            added += 1

    # 2) 按「主题+行为」聚合（观察层不命名不归类，只做场景聚合）
    groups: dict[tuple, list[dict]] = {}
    for o in profile["observations"]:
        groups.setdefault((o.get("topic"), o.get("behavior")), []).append(o)

    # 3) 划分观察层：已达稳定模式（既有或本次达标）的从观察层挪走
    remaining: list[dict] = []
    for o in profile["observations"]:
        topic, behavior = o.get("topic"), o.get("behavior")
        if not topic:
            remaining.append(o)
            continue
        prefix = f"主题「{topic}」在测验中{_behavior_label(behavior)}"
        promoted = next(
            (p for p in profile["stable_patterns"] if str(p.get("pattern", "")).startswith(prefix)), None
        )
        if promoted is not None or len(groups[(topic, behavior)]) >= EVIDENCE_THRESHOLD:
            continue  # 已归入稳定模式
        remaining.append(o)
    profile["observations"] = remaining

    # 4) 更新稳定模式（新建或追加证据）
    for (topic, behavior), members in groups.items():
        if not topic:
            continue
        label = _behavior_label(behavior)
        prefix = f"主题「{topic}」在测验中{label}"
        evidence = [
            dict(m.get("evidence") or {}) | {"scene": m.get("scene", ""), "date": m.get("date", "")}
            for m in members
        ]
        found = next(
            (p for p in profile["stable_patterns"] if str(p.get("pattern", "")).startswith(prefix)), None
        )
        if found is not None:
            # 已有稳定模式 → 追加证据（证据只会更强）
            merged = _merge_evidence(found["evidence"], evidence)
            found["evidence"] = merged
            found["pattern"] = f"{prefix}（{len(merged)} 条独立证据）"
            found.setdefault("promoted_at", date.today().isoformat())
        elif len(members) >= EVIDENCE_THRESHOLD:
            # 达到独立证据阈值 → 新建稳定模式（附证据）
            profile["stable_patterns"].append(
                {
                    "pattern": f"{prefix}（{len(evidence)} 条独立证据）",
                    "promoted_at": date.today().isoformat(),
                    "evidence": evidence,
                }
            )
        # 低于阈值且无既有稳定模式 → 留在观察层（永不从一次观察升级成画像）
    return added


async def _collect_stats(db: AsyncSession) -> dict:
    """收集近期学习数据（驱动演化 + 观察提炼）。"""
    total = (await db.execute(select(func.count()).select_from(QuizAttempt))).scalar_one()
    correct = (
        await db.execute(select(func.count()).select_from(QuizAttempt).where(QuizAttempt.is_correct == True))  # noqa: E712
    ).scalar_one()
    weak = (
        await db.execute(select(func.count()).select_from(SkillTopic).where(SkillTopic.status == "weak"))
    ).scalar_one()
    topics = (await db.execute(select(SkillTopic))).scalars().all()
    avg_mastery = (sum(t.current_mastery for t in topics) / len(topics)) if topics else 0.0
    due = (
        await db.execute(select(func.count()).select_from(FsrsCard).where(FsrsCard.due_date <= datetime.utcnow()))
    ).scalar_one()
    attempts = (await db.execute(select(QuizAttempt).order_by(QuizAttempt.id.desc()).limit(20))).scalars().all()
    recent_attempts = [
        {
            "id": a.id,
            "topic": a.topic,
            "is_correct": bool(a.is_correct),
            "score": a.score,
            "judge_feedback": (a.judge_feedback or "")[:80],
            "date": a.created_at.date().isoformat() if a.created_at else "",
        }
        for a in attempts
    ]
    return {
        "total_attempts": int(total),
        "correct_rate": round(correct / total, 3) if total else 0.0,
        "weak_count": int(weak),
        "avg_mastery": round(avg_mastery, 3),
        "due_review_cards": int(due),
        "topic_count": len(topics),
        "recent_attempts": recent_attempts,  # 观察提炼的数据源（场景+行为）
    }


def _rule_based_evolve(stats: dict) -> tuple[dict, str]:
    """确定性演化（无 LLM）：基于统计数据调整策略参数。"""
    policy = dict(DEFAULT_POLICY)
    rationale: list[str] = []
    if stats["correct_rate"] < 0.5 and stats["total_attempts"] > 0:
        policy["task_volume_per_day"] = max(1, policy["task_volume_per_day"] - 1)
        rationale.append("答对率低，降低每日任务量")
    elif stats["correct_rate"] > 0.8 and stats["total_attempts"] > 10:
        policy["task_volume_per_day"] += 1
        rationale.append("答对率高，可增加任务量")
    if stats["weak_count"] >= 2:
        policy["strengthen_multiplier"] = min(3, policy["strengthen_multiplier"] + 1)
        rationale.append("弱项较多，加强任务加密")
    if stats["due_review_cards"] > 10:
        policy["review_frequency"] = min(5, policy["review_frequency"] + 1)
        rationale.append("复习积压，提高复习频率")
    if stats["avg_mastery"] >= 0.8 and stats["weak_count"] == 0:
        policy["quiz_per_week"] = min(5, policy["quiz_per_week"] + 1)
        rationale.append("整体掌握度高，增加自测强度")
    return policy, "；".join(rationale) or "数据正常，维持当前策略"


def _reflexion_phase1_prompt(current_policy: dict, profile: dict, stats: dict) -> str:
    """Reflexion 阶段一（反思）：基于数据产出策略草稿。"""
    return (
        "你是学习教练。基于近期学习数据反思并改进教学策略。只输出 JSON：\n"
        '{"rationale": "反思一句话", "suggested_policy": {"task_volume_per_day": 整数, '
        '"review_frequency": 整数, "strengthen_multiplier": 整数, "quiz_per_week": 整数}}\n\n'
        f"当前策略：{json.dumps(current_policy, ensure_ascii=False)}\n"
        f"学习者画像（三层记忆）：{json.dumps(profile, ensure_ascii=False)}\n"
        f"近期数据：{json.dumps(stats, ensure_ascii=False)}"
    )


def _reflexion_phase2_prompt(
    draft: dict, draft_rationale: str, profile: dict, stats: dict
) -> str:
    """Reflexion 阶段二（自我批判 + 自我修正）：批判草稿并给出修正版。

    批判依据 = 成功/失败信号（答对率/弱项/掌握度）与学习者画像——找出草稿
    与数据/画像的矛盾或遗漏（如未应对弱项、任务量与能力不匹配、参数越界）。
    """
    return (
        "你是严谨的学习策略评审。以下策略草案可能有问题。请：\n"
        "1. 批判草案与学习者画像、近期数据的匹配度，指出遗漏或矛盾\n"
        "   （例如：弱项多却未加强加密；答对率低却任务量过大；参数越界）；\n"
        "2. 依据批判给出修正后的策略。\n"
        "只输出 JSON：{\"critique\": \"批判要点\", \"rationale\": \"最终理由\", "
        "\"suggested_policy\": {四个策略参数}}\n\n"
        f"草案：{json.dumps(draft, ensure_ascii=False)}\n"
        f"草案理由：{draft_rationale}\n"
        f"学习者画像：{json.dumps(profile, ensure_ascii=False)}\n"
        f"近期数据：{json.dumps(stats, ensure_ascii=False)}"
    )


async def _llm_reflexion(
    llm_client: LLMClient, current_policy: dict, profile: dict, stats: dict
) -> tuple[dict, str, int]:
    """Reflexion 三阶段循环：反思草稿 → 自我批判 → 自我修正，最多 N 轮。

    返回 (suggested, rationale, rounds)；LLM 任一步失败抛异常，调用方回退规则演化。
    """
    suggested = dict(current_policy)
    rationale = ""
    for _ in range(1, REFLEXION_MAX_ROUNDS + 1):
        # 阶段一：反思 → 草稿
        content, _ = await llm_client.chat(
            [
                {"role": "system", "content": "你是结构化 JSON 输出器，只输出 JSON。"},
                {
                    "role": "user",
                    "content": _reflexion_phase1_prompt(current_policy, profile, stats),
                },
            ],
            temperature=0.4,
        )
        data = _extract_json(content)
        draft = data.get("suggested_policy", {})
        draft_rationale = str(data.get("rationale", ""))
        if not isinstance(draft, dict):
            raise ValueError("反思草稿不是对象")
        # 阶段二：自我批判 + 自我修正
        content2, _ = await llm_client.chat(
            [
                {"role": "system", "content": "你是结构化 JSON 输出器，只输出 JSON。"},
                {
                    "role": "user",
                    "content": _reflexion_phase2_prompt(
                        draft, draft_rationale, profile, stats
                    ),
                },
            ],
            temperature=0.3,
        )
        data2 = _extract_json(content2)
        revised = data2.get("suggested_policy", {})
        suggested = revised if isinstance(revised, dict) else draft
        rationale = str(data2.get("rationale") or data2.get("critique") or draft_rationale)
    return suggested, rationale, REFLEXION_MAX_ROUNDS


async def evolve_policy(
    db: AsyncSession,
    llm_client: LLMClient | None = None,
) -> CoachPolicy:
    """Reflexion 演化：产出新版本策略并激活。

    Reflexion 三阶段（LLM 路径）：反思草稿 → 自我批判 → 自我修正，修正版才采纳；
    无 LLM 走规则演化，两者都过 _clamp_policy 确定性钳制（correction 兜底）。
    三层学习者画像（feynman-tutor note-management）随每次演化合并新观察，
    达到 ≥ EVIDENCE_THRESHOLD 条独立证据才升级为稳定模式；画像以 additive 字段
    「learner_profile」写入策略 content，既有参数键与返回结构保持兼容。
    """
    stats = await _collect_stats(db)

    current_result = await db.execute(
        select(CoachPolicy).where(CoachPolicy.status == "active").order_by(CoachPolicy.version.desc())
    )
    current = current_result.scalars().first()
    current_policy = current.content if current else DEFAULT_POLICY

    # 三层画像：读当前 → 合并本次观察 → 按证据阈值升级
    profile = await _load_learner_profile(db, current)
    _merge_learner_profile(profile, _build_observations(stats))

    rationale = ""
    suggested = dict(current_policy)
    used_llm = False

    if llm_client is not None:
        try:
            # Reflexion 三阶段：反思草稿 → 自我批判 → 自我修正，修正版才采纳
            suggested, rationale, _rounds = await _llm_reflexion(
                llm_client, current_policy, profile, stats
            )
            used_llm = True
        except Exception as e:  # noqa: BLE001
            logger.warning("LLM Reflexion 失败，走规则演化: %s", e)

    if not used_llm:
        suggested, rationale = _rule_based_evolve(stats)

    # 确定性自我修正：参数越界钳制（Reflexion correction 兜底，两路径都过）
    suggested = _clamp_policy(suggested)
    # 学习者画像：additive 字段写入策略内容（保持既有参数键兼容）
    suggested[LEARNER_PROFILE_KEY] = profile

    # 归档旧版本，激活新版本
    if current is not None:
        current.status = "archived"
    version = (current.version + 1) if current else 1
    new_policy = CoachPolicy(
        name="learning",
        content=suggested,
        version=version,
        status="active",
        rationale=rationale,
    )
    db.add(new_policy)
    await db.commit()
    await db.refresh(new_policy)
    return new_policy

"""判卷服务：证据化评分（Feynman-Loop 启发）+ scry 确定性判对。

LLM 只产出得分点（每点含用户答案逐字引用），总分由代码计算：
score = Σ(point.score) / Σ(point.max)。防 LLM 判官放水。
无 LLM / 解析失败时降级：选择题规则比对（scry 归一化增强层），简答题标中性待人工。

scry 增强层移植自 scry grading.rs（vendor/learning/scry/crates/memory-engine-core/src/grading.rs）：
NFKD 去组合符 + 小写 + 非字母数字→空格 + 等价组整词替换 + 忽略词剔除 + levenshtein 近误判定。
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from models.quiz import QuizQuestion
from services.llm.client import LLMClient

logger = logging.getLogger(__name__)

_GRADER_PROMPT = """你是严格公正的阅卷老师。根据标准答案评估用户答案，输出得分点。
只输出 JSON，不要解释：
{{"score_points": [
  {{"point": "得分点描述", "quote": "用户答案中支持该点的逐字引用（无则空串）", "score": 0或1, "max": 1}}
], "feedback": "一句话评语"}}
要求：
- 2-4 个得分点，覆盖关键概念/逻辑/细节
- 每个得分点必须 quote 用户答案原文，禁止空泛或臆造
- 用户答非所问或全错时，各点 score=0

标准答案：{answer}
用户答案：{user_answer}
"""


@dataclass
class GradeResult:
    score: float  # 0-1
    feedback: str
    evaluated_by: str  # llm / code
    score_points: list[dict] = field(default_factory=list)
    evidence_failures: int = 0  # 声称引用但代码找不到的次数（已降级）
    is_correct: bool | None = None  # 判对标记（与路由 score>=0.8 口径一致，additive）


def score_from_points(points: list[dict]) -> float:
    """由代码计算总分：Σscore / Σmax。防 LLM 直接给分放水。"""
    total_max = sum(float(p.get("max", 1)) for p in points)
    if total_max <= 0:
        return 0.0
    return sum(float(p.get("score", 0)) for p in points) / total_max


def _normalize(text: str) -> str:
    """规范化文本用于引用校验（去空白/常见标点）。"""
    import re

    return re.sub(r"[\s，。！？、；：,.!?;:'\"‘’“”（）()\[\]]", "", text or "")


# ---- 模糊兜底（升级自 Feynman-Loop verification.py）----
# 引用短于此长度证明不了什么（"它"、"这个链条"），视为缺失证据。
_MIN_EVIDENCE_CHARS = 10
# 模糊兜底比例下限：引用字符的 ≥90% 按顺序出现在原文才算命中。
# 刻意收紧：只救转写噪声（一个智能引号/一个漏字），绝不放行复述冒充引用。
_FUZZY_FLOOR = 0.9


def _norm(text: str) -> str:
    """空白/大小写归一（保留标点，供 in-order 顺序匹配使用）。"""
    return " ".join(text.casefold().split())


def evidence_supported(text: str, evidence: str) -> bool:
    """证据引用是否真实存在于原文（规范化、近逐字）。升级自 Feynman-Loop verification.py。

    模糊规则：引用字符的 ≥90% 必须按顺序出现在原文中（匹配块求和）。
    能容忍漏掉一个词或一处智能引号差异；复述或臆造的引用达不到 90% 顺序重叠。
    """
    ev, body = _norm(evidence), _norm(text)
    if len(ev) < _MIN_EVIDENCE_CHARS or not body:
        return False
    if ev in body:
        return True
    sm = SequenceMatcher(None, body, ev, autojunk=False)
    matched = sum(b.size for b in sm.get_matching_blocks())
    return matched >= int(len(ev) * _FUZZY_FLOOR)


def verify_quotes(points: list[dict], source_text: str) -> tuple[list[dict], int]:
    """证据校验（升级自 Feynman-Loop verification.py 的两层设计）。

    快速路径：规范化（去空白/常见标点）子串包含——处理中英文标点差异；
    兜底：in-order ≥90% 顺序匹配（evidence_supported）——智能引号/漏字不误降级。
    两者都不中 → 该点降级为 0 分并计入 evidence_failures。防 LLM 编造引用放水。
    """
    src = _normalize(source_text)
    verified: list[dict] = []
    failures = 0
    for p in points:
        quote = str(p.get("quote", "")).strip()
        if quote:
            if _normalize(quote) not in src and not evidence_supported(source_text, quote):
                p["score"] = 0
                failures += 1
        verified.append(p)
    return verified, failures


# ---- scry 确定性 Grader（移植自 scry grading.rs）----
# 归一化管线：NFKD 去组合符 → 小写 → 非字母数字→空格 → 折叠空白；
# 再按长度降序整词替换等价组别名（防子串误替换），最后剔除忽略词。
# 近误判定：levenshtein 距离 ≤ near_miss_threshold 判 Close（部分分/标记），否则判错。


def _base_normalize(value: str) -> str:
    """NFKD 去组合符 + 小写 + 非字母数字→空格 + 折叠空白。移植自 scry grading.rs::base_normalize。"""
    text = value or ""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    lowered = stripped.lower()
    mapped = "".join(ch if (ch.isalnum() or ch.isspace()) else " " for ch in lowered)
    return " ".join(mapped.split())


def _apply_equivalence_groups(value: str, groups: Sequence[Sequence[str]]) -> str:
    """等价组：组内除 canonical 外均为别名，整词替换为 canonical。移植自 scry grading.rs::apply_equivalence_groups。"""
    replacements: list[tuple[str, str]] = []
    for group in groups:
        entries = [_base_normalize(entry) for entry in group]
        if len(entries) >= 2:
            canonical = entries[0]
            for alias in entries[1:]:
                if alias and alias != canonical:
                    replacements.append((alias, canonical))
    # 按别名长度降序替换，防止短别名先匹配吃掉长别名（如 "o" vs "oh"）。
    replacements.sort(key=lambda pair: len(pair[0]), reverse=True)
    return _replace_whole_tokens(value, replacements)


def _strip_ignored_tokens(value: str, ignored_tokens: Sequence[str]) -> str:
    """剔除忽略词（整词匹配）。移植自 scry grading.rs::strip_ignored_tokens。"""
    replacements = [
        (norm, "")
        for token in ignored_tokens
        if (norm := _base_normalize(token))
    ]
    return _replace_whole_tokens(value, replacements)


def _replace_whole_tokens(value: str, replacements: Sequence[tuple[str, str]]) -> str:
    """按空白分词的整词替换（不做子串替换）。移植自 scry grading.rs::replace_whole_tokens。"""
    out: list[str] = []
    for token in value.split():
        for frm, to in replacements:
            if token == frm:
                token = to
                break
        if token:
            out.append(token)
    return " ".join(out)


def normalize_answer(
    value: str,
    *,
    equivalence_groups: Sequence[Sequence[str]] = (),
    ignored_tokens: Sequence[str] = (),
) -> str:
    """scry 完整归一化：供"用户答案 vs 正确答案"比对（选择题/填空题）。移植自 scry grading.rs::normalize_for_comparison。

    示例：``normalize_answer("  CHARLIE! ") == "charlie"``，``normalize_answer("crédō") == "credo"``。
    """
    normalized = _base_normalize(value)
    if not normalized:
        return normalized
    normalized = _apply_equivalence_groups(normalized, equivalence_groups)
    normalized = _strip_ignored_tokens(normalized, ignored_tokens)
    return " ".join(normalized.split())


def _near_miss_threshold(length: int) -> int:
    """近误阈值：≤4→0, 5-8→1, ≥9→2。移植自 scry grading.rs::near_miss_threshold。"""
    if length <= 4:
        return 0
    if length <= 8:
        return 1
    return 2


def _levenshtein(left: str, right: str) -> int:
    """字符级编辑距离（Rust 移植）。移植自 scry grading.rs::levenshtein。"""
    if left == right:
        return 0
    right_chars = list(right)
    previous = list(range(len(right_chars) + 1))
    for left_idx, left_char in enumerate(left):
        current = [left_idx + 1]
        for right_idx, right_char in enumerate(right_chars):
            insertion = current[right_idx] + 1
            deletion = previous[right_idx + 1] + 1
            substitution = previous[right_idx] + (left_char != right_char)
            current.append(min(insertion, deletion, substitution))
        previous = current
    return previous[len(right_chars)]


def answers_match(
    submitted: str,
    accepted: str | Sequence[str],
    *,
    equivalence_groups: Sequence[Sequence[str]] = (),
    ignored_tokens: Sequence[str] = (),
) -> str:
    """判定用户答案与标准答案的关系，返回 ``"exact" | "close" | "none"``。

    - ``exact``：归一化后相等（判对，如 "charlie"/"CHARLIE!"/"charlie," 对 "Charlie"）；
    - ``close``：归一化后 levenshtein 距离 ≤ 阈值（近误，给部分分/标记）；
    - ``none``：判错。
    移植自 scry grading.rs::grade_normalized_exact（Correct/Close/Wrong 三段）。
    """
    if isinstance(accepted, str):
        accepted = (accepted,)
    norm_submitted = normalize_answer(
        submitted, equivalence_groups=equivalence_groups, ignored_tokens=ignored_tokens
    )
    norm_accepted = [
        normalize_answer(a, equivalence_groups=equivalence_groups, ignored_tokens=ignored_tokens)
        for a in accepted
    ]
    if norm_submitted in norm_accepted:
        return "exact"
    if norm_submitted and any(
        cand and _levenshtein(norm_submitted, cand) <= _near_miss_threshold(len(cand))
        for cand in norm_accepted
    ):
        return "close"
    return "none"


def _strip_option_prefix(text: str) -> str:
    """去掉选项前缀（"A. " / "A)" / "1. "）得到纯选项文本；无前缀则原样返回。"""
    m = re.match(r"^\s*[a-dA-D1-4][.)、:：\-]\s*(.*)$", text or "")
    if m and m.group(1):
        return m.group(1).strip()
    return (text or "").strip()


def _correct_option_text(question: QuizQuestion) -> str | None:
    """选择题正确选项的文本（scry 增强层用）。

    answer 为字母/数字引用时映射到 options 对应项；answer 为完整文本时直接作为正确文本。
    """
    options = question.options or []
    answer = (question.answer or "").strip()
    if not options or not answer:
        return None
    letter = re.match(r"^([a-dA-D1-4])\s*[.)、:：\-]?\s*$", answer)
    if letter:
        ref = letter.group(1)
        pos = int(ref) - 1 if ref.isdigit() else ord(ref.upper()) - ord("A")
        if 0 <= pos < len(options):
            return _strip_option_prefix(str(options[pos]))
        return None
    return _strip_option_prefix(answer) or None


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


def _code_grade(question: QuizQuestion, user_answer: str) -> GradeResult:
    """确定性降级判卷：选择题规则比对（scry 归一化增强层），简答题中性待人工。"""
    ua = (user_answer or "").strip()
    if question.options:
        correct = (question.answer or "").strip().lower()
        # 快速路径：选项字母比对（兼容 "A" / "A)" / "a) 文本" 等）
        letter = re.match(r"^[a-dA-D1-4]", ua)
        ua_letter = letter.group(0).lower() if letter else ""
        if ua_letter and ua_letter == correct:
            return GradeResult(
                score=1.0, feedback="答对了！", evaluated_by="code", is_correct=True
            )

        # 增强层：scry 归一化比对——用户直接输入选项文本也判对
        # （如 "charlie"/"CHARLIE!"/"charlie," 对正确选项 "Charlie"），
        # levenshtein 近误（如 "Charle"）判部分分并标记。
        correct_text = _correct_option_text(question)
        if correct_text:
            verdict = answers_match(ua, correct_text)
            if verdict == "exact":
                return GradeResult(
                    score=1.0, feedback="答对了！", evaluated_by="code", is_correct=True
                )
            if verdict == "close":
                return GradeResult(
                    score=0.5,
                    feedback="很接近（近误判定），请对照选项确认。",
                    evaluated_by="code",
                    is_correct=False,
                )

        return GradeResult(
            score=0.0,
            feedback="答错了，请复习后重做。",
            evaluated_by="code",
            is_correct=False,
        )

    # 填空题（无选项）：scry 归一化判对；不匹配则中性待人工。
    verdict = answers_match(ua, question.answer or "")
    if verdict == "exact":
        return GradeResult(
            score=1.0, feedback="答对了！", evaluated_by="code", is_correct=True
        )
    if verdict == "close":
        return GradeResult(
            score=0.5,
            feedback="答案很接近（近误判定），请核对标准答案。",
            evaluated_by="code",
            is_correct=False,
        )
    return GradeResult(
        score=0.5,
        feedback="简答题在未配置 LLM 时无法自动判卷，请人工评估。",
        evaluated_by="code",
        is_correct=False,
    )


async def grade(
    question: QuizQuestion,
    user_answer: str,
    llm_client: LLMClient | None = None,
) -> GradeResult:
    """判卷：LLM 证据化评分，失败降级到规则。"""
    # Choice grading is deterministic; avoid remote LLM latency and token cost.
    # Free-form answers continue through evidence-based LLM grading below.
    if question.options:
        return _code_grade(question, user_answer)
    if llm_client is not None:
        prompt = _GRADER_PROMPT.format(answer=question.answer, user_answer=user_answer)
        try:
            content, _ = await llm_client.chat(
                [
                    {"role": "system", "content": "你是结构化 JSON 输出器，只输出 JSON。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0,
            )
            data = _extract_json(content)
            points = data.get("score_points", [])
            if points:
                # 证据校验：quote 找不到则降级该点（防编造引用放水）
                points, failures = verify_quotes(points, user_answer)
                score = score_from_points(points)
                feedback = data.get("feedback", "已判卷")
                return GradeResult(
                    score=score,
                    feedback=feedback,
                    evaluated_by="llm",
                    score_points=points,
                    evidence_failures=failures,
                    is_correct=score >= 0.8,
                )
        except Exception as e:  # noqa: BLE001
            logger.warning("LLM 判卷失败，降级规则: %s", e)

    return _code_grade(question, user_answer)

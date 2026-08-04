"""对话上下文压缩（升级自 anything-llm cannonball 15/15/70 预算划分 + NextChat estimateTokenLength / cherry-studio 压缩管线思想）。

历史消息超过阈值时，把最旧的一部分压缩为摘要注入 system，
只保留最近 N 条原文，避免上下文无限膨胀。
无 LLM 时降级为预算感知的规则截断（cannonball）。

预算划分（anything-llm cannonball）：
- system 部分占 15% / history 占 15% / user（当前问题）占 70%。
- history 超预算时从中间双向删（cannonball），优先保留最近 3 条。
token 估值用 NextChat estimateTokenLength（ASCII 0.25/其他 0.5/CJK 1.5），零依赖。

工具对原子化（cherry-studio janitor groupIntoTurns）：
- 压缩切分只在 turn 边界发生，永不拆散 assistant+tool_calls+tool results 原子对；
- 纯对话（无 tool_calls）退化为保留 assistant+user 消息对完整性。
"""

from __future__ import annotations

import logging

from services.llm.client import LLMClient

logger = logging.getLogger(__name__)

COMPRESS_THRESHOLD = 24  # 超过此条数触发压缩
COMPRESS_KEEP = 14       # 压缩后保留的最近消息条数

# 15/15/70 token 预算划分（anything-llm cannonball）
SYSTEM_BUDGET_RATIO = 0.15
HISTORY_BUDGET_RATIO = 0.15
USER_BUDGET_RATIO = 0.70
PRESERVE_RECENT = 3       # history 超预算时优先保留的最近消息条数

# 默认上下文窗口（token，字符级估值）；provider 无窗口字段时使用
DEFAULT_CONTEXT_WINDOW = 8192

_TRUNC_MARKER = "\n\n--早期对话已截断--\n\n"

_SUMMARY_PROMPT = """把下面的对话早期内容压缩成一段学习上下文摘要（50-100字），保留关键知识点、已解决的问题、用户的薄弱点信号。只输出摘要文本。"""


def _char_est(ch: str) -> float:
    """单字符 token 估值：ASCII 字母 0.25 / 其他 ASCII 0.5 / 其余 Unicode（含 CJK）1.5。"""
    code = ord(ch)
    if code < 128:
        return 0.25 if 65 <= code <= 122 else 0.5
    return 1.5


def estimate_tokens(text: str) -> float:
    """字符级 token 估值（升级自 NextChat estimateTokenLength）。

    ASCII 字母按 0.25、其他 ASCII 按 0.5、CJK 及其他 Unicode 按 1.5 估算。
    零依赖，足够用于 15/15/70 预算划分与截断决策。
    """
    return sum(_char_est(ch) for ch in text)


def _cannonball(text: str, target_tokens: float | None = None, keep_ratio: float = 0.4) -> str:
    """AnythingLLM Cannonball 中部截断：保留首尾、删中间，双向往外扩。

    升级自 anything-llm cannonball：
    - target_tokens 给定时按字符级估值左右各占一半预算双向往外扩，
      确保截断结果塞进目标预算（预算感知）；
    - 未给定时退化到旧行为（按字符长度 keep_ratio 比例截断）。
    """
    if not text:
        return text

    if target_tokens is None:
        # 旧行为：字符长度比例截断
        if len(text) <= 2000:
            return text
        keep = int(len(text) * keep_ratio)
        return text[: keep // 2] + _TRUNC_MARKER + text[-(keep // 2):]

    total = estimate_tokens(text)
    if total <= target_tokens:
        return text

    # 为省略号预留预算，剩余预算左右各一半（双向往外扩）
    target = max(0.0, target_tokens - estimate_tokens(_TRUNC_MARKER))
    half = target / 2.0

    left = 0
    used = 0.0
    while left < len(text) and used + _char_est(text[left]) <= half:
        used += _char_est(text[left])
        left += 1

    right = len(text)
    used = 0.0
    while right > left and used + _char_est(text[right - 1]) <= half:
        used += _char_est(text[right - 1])
        right -= 1

    if left >= right:
        return text
    return text[:left] + _TRUNC_MARKER + text[right:]


def allocate_budget(context_window: int = DEFAULT_CONTEXT_WINDOW) -> tuple[int, int, int]:
    """15/15/70 token 预算划分（anything-llm cannonball）。

    返回 (system, history, user) 三份预算，分别占窗口的 15% / 15% / 70%。
    """
    system_budget = int(context_window * SYSTEM_BUDGET_RATIO)
    history_budget = int(context_window * HISTORY_BUDGET_RATIO)
    user_budget = int(context_window * USER_BUDGET_RATIO)
    return system_budget, history_budget, user_budget


def trim_history(history: list[dict], history_budget: int) -> list[dict]:
    """history 超预算时从中间双向删（cannonball），优先保留最近 3 条。

    升级自 anything-llm messageArrayCompressor 的 compressedHistory 分支：
    - 从最近往回遍历，未超预算则整条保留；
    - 超预算时：最近 PRESERVE_RECENT 条 cannonball 压缩以塞进预算
      （每条至多占 history 预算一半左右，超出则丢弃）；
    - 更旧的直接丢弃并停止（最近历史最有价值）。
    返回按原顺序（旧→新）排列的裁剪后列表；不修改入参。
    """
    if not history:
        return history
    if history_budget <= 0:
        return []

    max_component = history_budget / 2.2  # anything-llm 单条至多 ~45% history 预算
    recent = min(PRESERVE_RECENT, len(history))
    kept: list[dict] = []
    used = 0.0

    for i, msg in enumerate(reversed(history)):
        content = msg.get("content", "")
        cost = estimate_tokens(content)

        if used + cost <= history_budget:
            kept.append(msg)
            used += cost
            continue

        # 超预算：仅最近 recent 条允许压缩；更旧的丢弃并停止
        if i >= recent:
            break

        target = min(history_budget - used, max_component)
        trimmed = _cannonball(content, target_tokens=target)
        new_cost = estimate_tokens(trimmed)
        if used + new_cost > history_budget:
            continue  # 压缩后仍超预算，丢弃该条
        kept.append({**msg, "content": trimmed})
        used += new_cost

    kept.reverse()
    return kept


def trim_to_budget(text: str, budget: float) -> str:
    """把任意文本（system prompt / 用户消息）压缩进预算（cannonball，中间双向删）。"""
    return _cannonball(text, target_tokens=budget)


def group_turns(messages: list[dict]) -> list[tuple[int, int]]:
    """把扁平消息数组按原子 turn 分组（移植自 cherry-studio janitor groupIntoTurns）。

    分组规则：
    - assistant 带 tool_calls → 与后续全部 tool 结果合并为一个原子 turn；
    - 无 tool_calls（纯对话）→ 退化为保留 assistant+user 消息对完整性：
      assistant 与其后的 user 绑为一个 turn，保证压缩切分不拆散问答对；
    - 其余（user / system / tool / 孤立 assistant）单条成组。
    返回 (start, end) 半开区间列表，切分只在 turn 边界发生。不修改入参。
    """
    turns: list[tuple[int, int]] = []
    i = 0
    n = len(messages)
    while i < n:
        msg = messages[i]
        role = msg.get("role")
        if role == "assistant" and msg.get("tool_calls"):
            # 原子 turn：assistant + 后续全部 tool 结果
            start = i
            i += 1
            while i < n and messages[i].get("role") == "tool":
                i += 1
            turns.append((start, i))
        elif role == "assistant":
            # 纯对话退化：assistant + 其后的 user 绑为一个 turn（不拆散问答对）
            start = i
            i += 1
            if i < n and messages[i].get("role") == "user":
                i += 1
            turns.append((start, i))
        else:
            turns.append((i, i + 1))
            i += 1
    return turns


def _turn_split_index(messages: list[dict], keep_messages: int) -> int:
    """在 turn 边界上确定保留起点索引（旧→新），保证不拆散工具对/问答对。

    group_turns 原子分组后，从最近往回累计消息数，覆盖到 keep_messages 即停，
    返回第一个被保留 turn 的 startIndex（cherry-studio Janitor.evaluateBudget）。
    返回 0 表示全部保留（无可压缩的旧段）。
    """
    turns = group_turns(messages)
    kept = 0
    split = 0
    for start, end in reversed(turns):
        kept += end - start
        split = start
        if kept >= keep_messages:
            break
    return split


def slice_recent_turns(
    messages: list[dict], keep_messages: int = COMPRESS_KEEP
) -> list[dict]:
    """保留最近 keep_messages 条消息，但切分只在 turn 边界（不拆散工具对/问答对）。

    基于 group_turns 原子 turn 分组（cherry-studio janitor）：从最近往回累计，
    覆盖到 keep_messages 即停，返回其后的整段（原顺序）。不修改入参。
    返回的列表可能比 keep_messages 略多（一个原子 turn 内不中途拆开）。
    """
    return messages[_turn_split_index(messages, keep_messages):]


async def compress_history(
    messages: list[dict],
    llm_client: LLMClient | None = None,
) -> str | None:
    """压缩历史：返回摘要文本；无需压缩或失败时返回 None。"""
    if len(messages) <= COMPRESS_THRESHOLD:
        return None

    # 在 turn 边界上切分（cherry-studio janitor groupIntoTurns）：
    # 摘要覆盖旧段、保留最近段，切分永不拆散工具对/问答对
    split = _turn_split_index(messages, COMPRESS_KEEP)
    if split <= 0:
        return None
    old = messages[:split]
    text = "\n".join(f"{m['role']}: {m['content'][:200]}" for m in old)

    if llm_client is not None:
        try:
            content, _ = await llm_client.chat(
                [
                    {"role": "system", "content": "你是对话摘要器，只输出摘要。"},
                    {"role": "user", "content": f"{_SUMMARY_PROMPT}\n\n{text[:3000]}"},
                ],
                temperature=0.2,
            )
            if content.strip():
                return f"[早期对话已压缩] {content.strip()}"
        except Exception as e:  # noqa: BLE001
            logger.warning("对话压缩失败，降级 Cannonball: %s", e)

    # 无 LLM / 失败：预算感知 Cannonball 保首尾截断（比纯丢弃保留更多信息）
    return "[早期对话已压缩] " + _cannonball(text)

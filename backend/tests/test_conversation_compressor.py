"""对话压缩：estimate_tokens / _cannonball / 15-15-70 预算 / compress_history（纯函数，无需 DB）。"""

from __future__ import annotations

from services.conversation_compressor import (
    COMPRESS_THRESHOLD,
    _cannonball,
    allocate_budget,
    compress_history,
    estimate_tokens,
    group_turns,
    slice_recent_turns,
    trim_history,
)


def _messages(n: int, content: str = "内容x" * 30) -> list[dict]:
    return [
        {"role": "user" if i % 2 == 0 else "assistant", "content": content}
        for i in range(n)
    ]


# ── estimate_tokens（NextChat estimateTokenLength）──


def test_estimate_tokens_ascii_letters():
    assert estimate_tokens("hello") == 1.25  # 5 * 0.25


def test_estimate_tokens_cjk():
    assert estimate_tokens("你好") == 3.0  # 2 * 1.5


def test_estimate_tokens_mixed():
    # ASCII 字母 0.25 + 其他 ASCII（!、数字）0.5
    assert estimate_tokens("a!1") == 1.25


def test_estimate_tokens_empty():
    assert estimate_tokens("") == 0.0


# ── 15/15/70 预算划分 ──


def test_allocate_budget_ratios():
    assert allocate_budget(8000) == (1200, 1200, 5600)  # 15% / 15% / 70%


# ── cannonball 中部截断 ──


def test_cannonball_under_budget_returns_same():
    assert _cannonball("abc", target_tokens=10) == "abc"


def test_cannonball_cuts_middle_keeps_head_tail():
    text = "开头" + "中" * 200 + "结尾"
    out = _cannonball(text, target_tokens=30)
    assert out.startswith("开头")
    assert out.endswith("结尾")
    assert "--早期对话已截断--" in out
    assert estimate_tokens(out) <= 60


def test_cannonball_legacy_keep_ratio():
    # 未给 target_tokens 时按字符长度比例截断（旧行为）
    text = "x" * 3000
    out = _cannonball(text)
    assert len(out) < len(text)
    assert "--早期对话已截断--" in out


# ── trim_history：超预算从中间删、优先保留最近 ──


def test_trim_history_under_budget_returns_all():
    history = [{"role": "user", "content": "hi"}] * 3
    assert trim_history(history, 100) == history


def test_trim_history_drops_old_when_over_budget():
    # 每条 25 token（100 ASCII），预算 150 → 保留最近 6 条
    history = [{"role": "user", "content": "x" * 100}] * 20
    out = trim_history(history, 150)
    assert out == history[-6:]
    assert sum(estimate_tokens(m["content"]) for m in out) <= 150


def test_trim_history_cannonballs_recent_three():
    # 每条 200 token，预算 100 → 最近的 cannonball 压缩，塞不进的丢弃
    history = [{"role": "user", "content": "A" * 800}] * 3
    out = trim_history(history, 100)
    assert len(out) >= 1
    assert all("--早期对话已截断--" in m["content"] for m in out)
    assert sum(estimate_tokens(m["content"]) for m in out) <= 100


def test_trim_history_empty():
    assert trim_history([], 100) == []


# ── group_turns：工具对原子化（cherry-studio janitor groupIntoTurns）──


def test_group_turns_tool_pair_is_atomic():
    # assistant 带 tool_calls + 后续全部 tool 结果 → 一个原子 turn
    msgs = [
        {"role": "user", "content": "查一下"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "t1", "function": {"name": "search"}}]},
        {"role": "tool", "content": "结果A"},
        {"role": "tool", "content": "结果B"},
        {"role": "assistant", "content": "汇总"},
        {"role": "user", "content": "下一个"},
    ]
    # 末尾纯对话 assistant+user 绑为一个 turn（纯对话退化），不拆散
    assert group_turns(msgs) == [(0, 1), (1, 4), (4, 6)]


def test_group_turns_plain_dialogue_pairs_assistant_user():
    # 纯对话退化：assistant + 其后的 user 绑为一个 turn（不拆散问答对）
    msgs = [
        {"role": "user", "content": "q1"},
        {"role": "assistant", "content": "a1"},
        {"role": "user", "content": "q2"},
        {"role": "assistant", "content": "a2"},
    ]
    assert group_turns(msgs) == [(0, 1), (1, 3), (3, 4)]


def test_group_turns_trailing_assistant_is_single():
    # 末尾孤立 assistant（无后续 user）单条成组
    msgs = [
        {"role": "user", "content": "q"},
        {"role": "assistant", "content": "a"},
    ]
    assert group_turns(msgs) == [(0, 1), (1, 2)]


# ── slice_recent_turns：切分只在 turn 边界，不拆散工具对/问答对 ──


def test_slice_recent_turns_does_not_split_tool_pair():
    # 保留 2 条会落在 tool 对中间 → 自动扩展到整个原子 turn
    msgs = [
        {"role": "user", "content": "q"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "t1"}]},
        {"role": "tool", "content": "长结果" * 50},
        {"role": "assistant", "content": "总结"},
    ]
    out = slice_recent_turns(msgs, keep_messages=2)
    assert out == msgs[1:]  # assistant(tool_calls)+tool+assistant 整段保留


def test_slice_recent_turns_keeps_qa_pair():
    msgs = [
        {"role": "user", "content": "q1"},
        {"role": "assistant", "content": "a1"},
        {"role": "user", "content": "q2"},
        {"role": "assistant", "content": "a2"},
        {"role": "user", "content": "q3"},
    ]
    # keep=2：最近 2 条是 a2+q3（assistant+user 对）→ 整对保留，不拆散
    out = slice_recent_turns(msgs, keep_messages=2)
    assert out == msgs[3:]  # [a2, q3]
    assert out[0]["role"] == "assistant" and out[1]["role"] == "user"


def test_slice_recent_turns_keep_all_when_small():
    msgs = [{"role": "user", "content": "q1"}, {"role": "assistant", "content": "a1"}]
    assert slice_recent_turns(msgs, keep_messages=99) == msgs


# ── compress_history（LLM 摘要优先，失败降级 cannonball）──


async def test_compress_history_under_threshold_returns_none():
    assert await compress_history(_messages(COMPRESS_THRESHOLD)) is None


async def test_compress_history_llm_path():
    class _FakeLLM:
        async def chat(self, messages, temperature=0.3):
            assert messages[0]["role"] == "system"
            assert messages[1]["role"] == "user"
            return "摘要内容", None

    out = await compress_history(_messages(30), _FakeLLM())
    assert out == "[早期对话已压缩] 摘要内容"


async def test_compress_history_fallback_cannonball():
    # 无 LLM：降级预算感知 cannonball，保首尾截断
    out = await compress_history(_messages(30, content="内容" * 100), None)
    assert out.startswith("[早期对话已压缩] ")
    assert "--早期对话已截断--" in out

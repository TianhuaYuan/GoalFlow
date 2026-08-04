"""判卷 scry 确定性 Grader 测试：字符归一化管线 / 等价组 / 忽略词 / levenshtein 近误判定。

移植自 scry grading.rs（vendor/learning/scry/crates/memory-engine-core/src/grading.rs）：
- 归一化：NFKD 去组合符 + 小写 + 非字母数字→空格 + 等价组整词替换 + 忽略词剔除
- 近误：levenshtein ≤ near_miss_threshold（≤4→0, 5-8→1, ≥9→2）
"""

from __future__ import annotations

from models.quiz import QuizQuestion
from services.quiz_grader import (
    _code_grade,
    _near_miss_threshold,
    answers_match,
    grade,
    normalize_answer,
)


# ---- normalize_answer：字符归一化管线 ----


def test_normalize_answer_lowercases_and_strips_punctuation():
    assert normalize_answer("  CHARLIE! ") == "charlie"
    assert normalize_answer("charlie,") == "charlie"
    assert normalize_answer("charlie") == "charlie"


def test_normalize_answer_strips_diacritics_via_nfkd():
    # 移植自 scry：exact_grading_strips_diacritics_like_the_typescript_oracle
    assert normalize_answer("crédō") == "credo"


def test_normalize_answer_keeps_cjk_and_collapses_whitespace():
    assert normalize_answer("Pydantic 的核心特征  ") == "pydantic 的核心特征"


def test_normalize_answer_equivalence_groups_whole_token_only():
    # 等价组：整词替换（"oh"→"o"）；不得子串误替换（"abacus" 不能被 "ab"→"a" 破坏）
    text = normalize_answer(
        "Please glory to you oh lord",
        equivalence_groups=[["o", "oh"]],
        ignored_tokens=["please"],
    )
    assert text == "glory to you o lord"
    assert normalize_answer("abacus", equivalence_groups=[["a", "ab"]]) == "abacus"


def test_normalize_answer_ignored_tokens_removed_whole_word():
    assert normalize_answer("please credo", ignored_tokens=["please"]) == "credo"


def test_normalize_answer_empty_safe():
    assert normalize_answer("") == ""
    assert normalize_answer(None) == ""


# ---- answers_match：exact / close / none ----


def test_answers_match_exact_case_punctuation_whitespace_insensitive():
    # 移植自 scry：mcq_grading_is_case_and_punctuation_insensitive
    for submission in ["charlie", "Charlie", "  CHARLIE ", "charlie!", "charlie,"]:
        assert answers_match(submission, "Charlie") == "exact", submission


def test_answers_match_exact_multiple_accepted():
    assert answers_match("credo", ["Credo", "Belief"]) == "exact"


def test_answers_match_exact_with_equivalence_and_ignored():
    # 移植自 scry：exact_grading_handles_equivalence_ignored_tokens_and_near_misses
    assert (
        answers_match(
            "Please glory to you oh lord",
            "Glory to you, O Lord",
            equivalence_groups=[["o", "oh"]],
            ignored_tokens=["please"],
        )
        == "exact"
    )


def test_answers_match_close_levenshtein_near_miss():
    assert answers_match("punishmant", "punishment") == "close"
    assert answers_match("Charle", "Charlie") == "close"


def test_answers_match_none_when_clearly_wrong():
    assert answers_match("Delta", "Charlie") == "none"
    assert answers_match("b", "Alpha") == "none"
    assert answers_match("", "Alpha") == "none"


def test_answers_match_near_miss_threshold_strict_for_short():
    # 短词（≤4 字符）近误阈值=0：单次编辑距离也不判 close，只判 none
    assert answers_match("a", "ab") == "none"
    assert answers_match("reed", "read") == "none"


def test_near_miss_threshold_matches_scry_contract():
    assert _near_miss_threshold(0) == 0
    assert _near_miss_threshold(4) == 0
    assert _near_miss_threshold(5) == 1
    assert _near_miss_threshold(8) == 1
    assert _near_miss_threshold(9) == 2


# ---- _code_grade：选择题 scry 增强层 ----


def _choice(*, answer: str = "A", options: list | None = None) -> QuizQuestion:
    return QuizQuestion(
        topic="t",
        question="Which code word represents the letter C?",
        options=options or ["A. Charlie", "B. Delta", "C. Bravo", "D. Echo"],
        answer=answer,
    )


def test_code_grade_choice_letter_fast_path_unchanged():
    q = _choice()
    assert _code_grade(q, "A").score == 1.0
    assert _code_grade(q, "a) 文本").score == 1.0
    assert _code_grade(q, "B").score == 0.0
    assert _code_grade(q, "Z").score == 0.0


def test_code_grade_choice_typed_option_text_grades_correct():
    # 移植自 scry：mcq_grading_is_case_and_punctuation_insensitive
    q = _choice()
    for submission in ["charlie", "Charlie", "  CHARLIE ", "charlie!", "charlie,"]:
        result = _code_grade(q, submission)
        assert result.score == 1.0, submission
        assert result.is_correct is True, submission
    assert _code_grade(q, "Delta").score == 0.0


def test_code_grade_choice_near_miss_partial_credit():
    q = _choice()
    result = _code_grade(q, "Charle")  # 正确选项 "Charlie" 的近误
    assert result.score == 0.5
    assert result.is_correct is False
    assert "近误" in result.feedback


def test_code_grade_choice_plain_options_without_prefix():
    q = _choice(options=["Charlie", "Delta", "Bravo", "Echo"])
    assert _code_grade(q, "charlie").score == 1.0
    assert _code_grade(q, "Delta").score == 0.0


def test_code_grade_choice_answer_stored_as_full_text():
    # answer 直接存完整文本（非字母引用）也可判对
    q = _choice(answer="Charlie")
    assert _code_grade(q, "charlie").score == 1.0
    assert _code_grade(q, "Delta").score == 0.0


def test_code_grade_fill_in_blank_normalized_exact():
    q = QuizQuestion(topic="t", question="CRUD 中 R 的含义？", options=None, answer="Read")
    assert _code_grade(q, "read").score == 1.0
    assert _code_grade(q, "READ!").score == 1.0
    assert _code_grade(q, "Recover").score == 0.5  # 不匹配 → 中性待人工


def test_code_grade_fill_in_blank_near_miss_partial():
    q = QuizQuestion(topic="t", question="惩罚的英文？", options=None, answer="punishment")
    result = _code_grade(q, "punishmant")
    assert result.score == 0.5
    assert "近误" in result.feedback


# ---- grade()：返回结构兼容 ----


async def test_grade_keeps_return_structure():
    q = _choice()
    result = await grade(q, "charlie", None)
    assert result.score == 1.0
    assert result.feedback
    assert result.evaluated_by == "code"
    assert isinstance(result.score_points, list)
    assert result.evidence_failures == 0
    assert result.is_correct is True

    wrong = await grade(q, "Delta", None)
    assert wrong.score == 0.0
    assert wrong.is_correct is False
    assert wrong.evaluated_by == "code"

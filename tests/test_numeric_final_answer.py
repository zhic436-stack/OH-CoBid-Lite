"""numeric_exact 取「最终答案」而不是「第一个数字」的回归测试。

背景：早期实现取文中第一个数字，模型若写过程
「先算 3x4=12，再加 5 得 17」会被误判成 3，导致正确答案被判错。
"""

from ohcobid.tasks.validators import numeric_exact


def _passes(answer, expected):
    return numeric_exact(answer, expected, {}).ok


def test_pure_number():
    assert _passes("17", 17)
    assert _passes(17, 17)
    assert _passes(17.0, 17)


def test_explicit_answer_marker():
    assert _passes("答案是 17", 17)
    assert _passes("答案：17", 17)
    assert _passes("答: 17", 17)
    assert _passes("结果为 17", 17)


def test_reasoning_before_final_answer_is_ignored():
    # 这是修复前会失败的核心场景
    assert _passes("先算 3x4=12，再加 5 得 17", 17)
    assert _passes("12 加 5 等于 17。", 17)


def test_last_line_wins():
    assert _passes("计算过程如下\n12\n17", 17)


def test_negative_and_decimal():
    assert _passes("答案：-2.5", -2.5)
    assert _passes("所以是 -2.5", -2.5)


def test_wrong_answer_still_fails():
    assert not _passes("答案是 12", 17)
    assert not _passes("先算 12，答案是 13", 17)


def test_no_number_is_schema_error():
    r = numeric_exact("没有数字", 17, {})
    assert not r.ok

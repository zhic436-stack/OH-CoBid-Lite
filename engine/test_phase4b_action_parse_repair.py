"""R15 根因回归：JSON 字符串内裸控制字符 ⇒ 无损编码修复（lossless）。

R15 真实证据：模型产出 `{"action":"write_file","path":"tests/...","content":"<2842 字符 Python 源码>"}`，
content 内含 87 个**裸换行** ⇒ `json.loads` 报 `Invalid control character` ⇒ 解析失败 ⇒
在 COMMIT_REQUIRED 下被误判为 MALFORMED_ACTION ⇒ 确定性 BLOCKED，动作被运行时丢弃。

修复原则：只修"外壳编码"，不改内容；字符序列逐字保留；
裸引号等**结构性歧义**不修（继续 fail closed）。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vdc_lite

NL = chr(10)
TAB = chr(9)
BS = chr(92)
DQ = chr(34)


def _envelope(content):
    return '{"action": "write_file", "path": "a.py", "content": "' + content + '"}'


def test_r15_shape_raw_newlines_in_content_now_parse_losslessly():
    content = "def test_a():" + NL + "    assert 1" + NL + NL + "    assert 2" + NL
    got = vdc_lite.parse_json(_envelope(content))
    assert isinstance(got, dict)
    assert got["action"] == "write_file"
    assert got["content"] == content


def test_raw_control_chars_preserved_exactly():
    for content in ["plain", "a" + NL + "b", TAB + "x", "end" + NL,
                    "mix" + NL + TAB + "end"]:
        got = vdc_lite.parse_json(_envelope(content))
        assert got is not None, repr(content)
        assert got["content"] == content, repr(content)


def test_invalid_backslash_escape_stays_fail_closed():
    """非法转义（`\\s`）是**另一类**缺陷（非控制字符编码），本轮不修 ⇒ 继续 fail closed。"""
    assert vdc_lite.parse_json(_envelope("back" + BS + "slash")) is None


def test_well_formed_json_unchanged():
    assert vdc_lite.parse_json('{"action":"list_dir","path":"."}') == {
        "action": "list_dir", "path": "."}


def test_fenced_well_formed_json_unchanged():
    fenced = "```json" + NL + '{"action":"list_dir","path":"."}' + NL + "```"
    assert vdc_lite.parse_json(fenced) == {"action": "list_dir", "path": "."}


def test_structural_ambiguity_still_fails_closed():
    assert vdc_lite.parse_json(_envelope("x" + DQ + "y")) is None
    assert vdc_lite.parse_json("我认为应该先阅读 project_runner.py") is None
    assert vdc_lite.parse_json("") is None


def test_repair_does_not_invent_or_drop_fields():
    raw = '{"action": "write_file", "path": "a.py", "content": "a' + NL + 'b"}'
    got = vdc_lite.parse_json(raw)
    assert sorted(got.keys()) == ["action", "content", "path"]


def test_valid_json_escape_sequences_still_decode_normally():
    """`\\n`（已转义）按 JSON 语义解码为换行 —— 修复不应改变合法转义语义。"""
    raw = '{"action": "write_file", "path": "a.py", "content": "x' + BS + 'ny"}'
    got = vdc_lite.parse_json(raw)
    assert got["content"] == "x" + NL + "y"

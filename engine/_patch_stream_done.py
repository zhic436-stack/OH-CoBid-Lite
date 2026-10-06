"""修 streaming 终止判定：`[DONE]` 是 SSE 协议的标准**正常结束**标记（中途断连不会有它）。

r167 机械证据：planner 长调用第 1 次尝试即成功（streaming 生效）；
critic(glm-4-flash) 失败于 "stream 未正常结束（无 finish_reason）" ⇒ 该上游只发 [DONE] 而不发 finish_reason。
正确规则（不放松 partial ≠ success）：
  * 正常结束 = 收到 [DONE] **或** 见到 finish_reason；
  * 连接在既无 [DONE] 也无 finish_reason 的情况下结束 ⇒ 仍按失败处理。
"""

import ast
import io

P = "gateway.py"
s = io.open(P, encoding="utf-8").read()

OLD = '''            data = line[5:].strip()
            if data == "[DONE]":
                break'''
assert s.count(OLD) == 1, "anchor1"
NEW = '''            data = line[5:].strip()
            if data == "[DONE]":
                _done = True          # SSE 协议的标准正常终止标记（中途断连不会出现）
                break'''
s = s.replace(OLD, NEW, 1)

OLD2 = '''    _saw_sse = False
    _raw_body = []'''
assert s.count(OLD2) == 1, "anchor2"
NEW2 = '''    _saw_sse = False
    _done = False
    _raw_body = []'''
s = s.replace(OLD2, NEW2, 1)

OLD3 = '''    if finish is None:
        raise GatewayError(KIND_TIMEOUT, "stream 未正常结束（无 finish_reason）⇒ 按失败处理")'''
assert s.count(OLD3) == 1, "anchor3"
NEW3 = '''    if finish is None and not _done:
        # 既无 finish_reason 也无 [DONE] ⇒ 流是被中途打断的 partial output，绝不当作成功。
        raise GatewayError(KIND_TIMEOUT, "stream 未正常结束（无 finish_reason 且无 [DONE]）⇒ 按失败处理")'''
s = s.replace(OLD3, NEW3, 1)
ast.parse(s)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("[patch] gateway: [DONE] 视为正常结束（partial 仍失败）")

# 追加针对性测试：[DONE] 结束但无 finish_reason ⇒ 成功；无 [DONE] 无 finish_reason ⇒ 失败（既有用例）
T = "test_phase4b_gateway_streaming.py"
t = io.open(T, encoding="utf-8").read()
if "test_done_marker_terminates_without_finish_reason" not in t:
    t += '''

def test_done_marker_terminates_without_finish_reason(monkeypatch):
    """部分上游只发 [DONE]、不发 finish_reason —— 这是正常结束，必须成功（内容仍要聚合）。"""
    lines = [_sse({"content": "A"}), _sse({"content": "B"}), b"data: [DONE]\\n\\n"]
    _install(monkeypatch, lines)
    res = gateway.call(_entry(), [{"role": "user", "content": "u"}], max_tokens=16, retries=0)
    assert res["ok"], res
    assert res["content"] == "AB", res


def test_interrupted_stream_still_fails(monkeypatch):
    """无 [DONE]、无 finish_reason ⇒ partial，绝不当作成功。"""
    lines = [_sse({"content": "only-partial"})]
    _install(monkeypatch, lines)
    res = gateway.call(_entry(), [{"role": "user", "content": "u"}], max_tokens=16, retries=0)
    assert res["ok"] is False, res
'''
    io.open(T, "w", encoding="utf-8", newline="\n").write(t)
    print("[test] 追加 2 项终止判定用例")

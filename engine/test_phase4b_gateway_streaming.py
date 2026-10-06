"""Phase 4B：canonical gateway 的 streaming transport 最小机检（HUMAN §8）。

覆盖：
  * multi-chunk content aggregation
  * reasoning_content aggregation
  * finish_reason propagation
  * partial stream failure ≠ success
  * empty completed stream → EMPTY_CONTENT（由既有 normalize 判定）
  * normal non-stream path unchanged
不重构 gateway；只验证 transport 聚合与既有语义的一致性。
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gateway                       # noqa: E402


class _Req:
    def __init__(self, lines):
        self._lines = lines


class _Resp:
    def __init__(self, lines):
        self._lines = lines

    def __iter__(self):
        return iter(self._lines)

    def read(self):
        return b"".join(self._lines)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _sse(delta=None, finish=None, usage=None):
    obj = {"model": "deepseek-v4-pro", "choices": [{"index": 0, "delta": dict(delta or {})}]}
    if finish:
        obj["choices"][0]["finish_reason"] = finish
    if usage:
        obj["usage"] = usage
    return ("data: " + json.dumps(obj) + "\n\n").encode("utf-8")


def _entry(stream=True):
    e = {"base_url": "https://x.invalid/v1", "api_key": "k", "model": "deepseek-v4-pro",
         "provider": "deepseek", "family": "deepseek"}
    if stream:
        e["request_dialect"] = {"stream": True}
    return e


def _install(monkeypatch, lines):
    monkeypatch.setattr(gateway.request, "urlopen", lambda req, timeout=None: _Resp(lines))


def test_multi_chunk_content_and_finish_reason(monkeypatch):
    lines = [_sse({"content": "A"}), _sse({"content": "B"}), _sse({}, finish="stop"),
             b"data: [DONE]\n\n"]
    _install(monkeypatch, lines)
    # 聚合层：finish_reason 必须传播到同一 payload 形状
    payload = gateway._aggregate_stream(_Req(lines), timeout=5)
    assert payload["choices"][0]["message"]["content"] == "AB", payload
    assert payload["choices"][0]["finish_reason"] == "stop", payload
    # 端到端：normalized result 与非流一致（content 可见）
    _install(monkeypatch, lines)
    res = gateway.call(_entry(), [{"role": "user", "content": "u"}], max_tokens=16, retries=0)
    assert res["ok"], res
    assert res["content"] == "AB", res


def test_reasoning_content_aggregated(monkeypatch):
    lines = [_sse({"reasoning_content": "r1"}), _sse({"reasoning_content": "r2"}),
             _sse({"content": "c"}), _sse({}, finish="stop"), b"data: [DONE]\n\n"]
    _install(monkeypatch, lines)
    payload = gateway._aggregate_stream(_Req(lines), timeout=5)
    msg = payload["choices"][0]["message"]
    assert msg["reasoning_content"] == "r1r2", msg
    assert msg["content"] == "c", msg
    assert payload["choices"][0]["finish_reason"] == "stop"


def test_partial_stream_is_not_success(monkeypatch):
    lines = [_sse({"content": "partial"})]          # 没有 finish_reason ⇒ 未正常结束
    _install(monkeypatch, lines)
    res = gateway.call(_entry(), [{"role": "user", "content": "u"}], max_tokens=16, retries=0)
    assert res["ok"] is False, res
    assert res["error"]["kind"] in (gateway.KIND_TIMEOUT, gateway.KIND_UNKNOWN), res


def test_empty_completed_stream_is_empty_content(monkeypatch):
    lines = [_sse({}), _sse({}, finish="stop"), b"data: [DONE]\n\n"]   # 正常结束但无内容
    _install(monkeypatch, lines)
    res = gateway.call(_entry(), [{"role": "user", "content": "u"}], max_tokens=16, retries=0)
    assert res["ok"] is False, res
    assert res["error"]["kind"] == gateway.KIND_EMPTY, res


def test_reasoning_only_stream_is_empty_content_with_diagnosis(monkeypatch):
    """r168 的真实形状（content 空、reasoning_content 非空）仍是 EMPTY_CONTENT —— 不放松；
    但错误信息必须自带成因证据，永久替代早期的一次性 debug dump。"""
    usage = {"prompt_tokens": 900, "completion_tokens": 8000}
    lines = [_sse({"reasoning_content": "thinking..." * 3}),
             _sse({}, finish="length", usage=usage), b"data: [DONE]\n\n"]
    _install(monkeypatch, lines)
    res = gateway.call(_entry(), [{"role": "user", "content": "u"}], max_tokens=8000, retries=0)
    assert res["ok"] is False and res["error"]["kind"] == gateway.KIND_EMPTY, res
    m = res["error"]["message"]
    assert "message.content 为空且无 tool_calls" in m, m
    assert "finish_reason=length" in m and "reasoning_len=33" in m, m
    assert "completion_tokens=8000" in m, m


def test_usage_from_stream_is_carried(monkeypatch):
    usage = {"prompt_tokens": 11, "completion_tokens": 3}
    lines = [_sse({"content": "x"}), _sse({}, finish="stop", usage=usage), b"data: [DONE]\n\n"]
    _install(monkeypatch, lines)
    payload = gateway._aggregate_stream(_Req(lines), timeout=5)
    assert payload.get("usage") == usage, payload


def test_non_stream_path_unchanged(monkeypatch):
    body = json.dumps({"model": "deepseek-v4-pro",
                       "choices": [{"index": 0, "message": {"content": "plain"},
                                    "finish_reason": "stop"}],
                       "usage": {"prompt_tokens": 1, "completion_tokens": 1}}).encode("utf-8")
    _install(monkeypatch, [body])
    res = gateway.call(_entry(stream=False), [{"role": "user", "content": "u"}], max_tokens=16, retries=0)
    assert res["ok"], res
    assert res["content"] == "plain"


def test_done_marker_terminates_without_finish_reason(monkeypatch):
    """部分上游只发 [DONE]、不发 finish_reason —— 这是正常结束，必须成功（内容仍要聚合）。"""
    lines = [_sse({"content": "A"}), _sse({"content": "B"}), b"data: [DONE]\n\n"]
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

"""Phase 4B：provider 边界必须直连（no_proxy 豁免）最小机检。

判别证据（2026-10-04，同一 critic 请求、同一 model/dialect/body）：
  * 经本机 env 代理：60.96s 抛 IncompleteRead(203 bytes read) ⇒ 长流被截断
  * 直连同一 host：168.3s / 194.4s 正常结束（finish_reason=stop，content 完整 JSON）

覆盖：
  * gateway.call 把 entry 的 provider host 加入 no_proxy/NO_PROXY（幂等、保留既有条目）
  * 豁免同时覆盖 non-stream 与 stream 两条 transport 路径
  * 帮助函数对无法解析的 base_url 返回 None 且不改 env
  * **wire 不变**：豁免不向请求体加入任何键（no_proxy 不是 wire key）
不重构 gateway；seam `gateway.request.urlopen` 原样保留（测试即通过 monkeypatch 它验证）。
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gateway                       # noqa: E402

_HOST = "lingyuapi.com"
_BASE = "https://lingyuapi.com/v1"
_KEY = "sk-not-a-real-key"


class _Resp:
    """最小响应替身：既支持 with/read()（non-stream），也支持迭代（stream）。"""

    def __init__(self, lines):
        self._lines = list(lines)

    def __iter__(self):
        return iter(self._lines)

    def read(self):
        return b"".join(self._lines)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Captured(Exception):
    pass


def _capture_urlopen(lines, captured):
    def _fake(req, timeout=None):
        captured["url"] = req.full_url
        captured["body"] = req.data
        return _Resp(lines)
    return _fake


def _nonstream_body():
    return json.dumps({"model": "gpt-5.5",
                       "choices": [{"index": 0, "message": {"content": "ok"},
                                    "finish_reason": "stop"}],
                       "usage": {"prompt_tokens": 1, "completion_tokens": 2}}).encode("utf-8")


def _sse_lines():
    return [
        b'data: {"model":"deepseek-v4-pro","choices":[{"index":0,"delta":{"content":"hi"}}]}\n',
        b'data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n',
        b"data: [DONE]\n",
    ]


def _entry(dialect=None):
    return {"base_url": _BASE, "api_key": _KEY, "model": "gpt-5.5",
            "family": "openai-gpt", "provider": "lingyu",
            "request_dialect": dict(dialect or {})}


def _resetted_env(monkeypatch):
    monkeypatch.setenv("https_proxy", "http://127.0.0.1:7899")
    monkeypatch.setenv("no_proxy", "localhost,127.0.0.1")
    monkeypatch.setenv("NO_PROXY", "localhost,127.0.0.1")


def _noproxy():
    """Windows 上 os.environ 的键大小写归一，统一从两个拼写里取值。"""
    return os.environ.get("no_proxy") or os.environ.get("NO_PROXY") or ""


def _parts():
    return [p.strip() for p in _noproxy().split(",") if p.strip()]


def test_helper_parses_host_and_is_idempotent(monkeypatch):
    monkeypatch.setenv("no_proxy", "localhost")
    assert gateway._exempt_provider_host_from_proxy(_BASE) == _HOST
    gateway._exempt_provider_host_from_proxy(_BASE)
    assert _parts() == ["localhost", _HOST], _parts()


def test_helper_returns_none_and_leaves_env_untouched_for_unparsable(monkeypatch):
    monkeypatch.setenv("no_proxy", "localhost")
    for bad in ("", None, "not a url", "/v1/chat/completions"):
        assert gateway._exempt_provider_host_from_proxy(bad) is None
    assert _parts() == ["localhost"], _parts()


def test_call_exempts_host_nonstream_and_keeps_existing_entries(monkeypatch):
    _resetted_env(monkeypatch)
    captured = {}
    monkeypatch.setattr(gateway.request, "urlopen", _capture_urlopen([_nonstream_body()], captured))
    res = gateway.call(_entry(), [{"role": "user", "content": "hi"}])
    assert res["ok"] is True, res
    assert captured["url"] == _BASE + "/chat/completions"
    assert _HOST in _parts(), _parts()
    assert "localhost" in _parts() and "127.0.0.1" in _parts(), _parts()


def test_call_exempts_host_on_stream_path(monkeypatch):
    _resetted_env(monkeypatch)
    captured = {}
    monkeypatch.setattr(gateway.request, "urlopen", _capture_urlopen(_sse_lines(), captured))
    res = gateway.call(_entry({"stream": True}), [{"role": "user", "content": "hi"}])
    assert res["ok"] is True, res
    assert res["content"] == "hi"
    assert _HOST in _parts(), _parts()


def test_transport_exemption_does_not_change_wire_body(monkeypatch):
    _resetted_env(monkeypatch)
    captured = {}
    monkeypatch.setattr(gateway.request, "urlopen", _capture_urlopen([_nonstream_body()], captured))
    gateway.call(_entry(), [{"role": "user", "content": "hi"}],
                 temperature=0.3, max_tokens=4000)
    body = json.loads(captured["body"].decode("utf-8"))
    assert set(body) == {"model", "messages", "temperature", "max_tokens"}, sorted(body)
    assert "stream" not in body
    # 豁免只体现在 env，不体现在 wire
    assert body["model"] == "gpt-5.5"


def test_stream_dialect_still_puts_stream_on_the_wire(monkeypatch):
    _resetted_env(monkeypatch)
    captured = {}
    monkeypatch.setattr(gateway.request, "urlopen", _capture_urlopen(_sse_lines(), captured))
    gateway.call(_entry({"stream": True, "thinking": {"type": "disabled"}}),
                 [{"role": "user", "content": "hi"}])
    body = json.loads(captured["body"].decode("utf-8"))
    assert body["stream"] is True
    assert body["thinking"] == {"type": "disabled"}

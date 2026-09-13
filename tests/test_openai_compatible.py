"""OpenAI 兼容客户端测试：用**本地 HTTP 服务器**，不触网。

重点验证四件事：

1. 请求是否符合协议（路径、鉴权头、消息体）；
2. ``usage`` 是否被正确解析——AI 成本指标完全依赖它；
3. 失败是否被**包装**成 ``error`` 而不是抛出（一次网络抖动不该毁掉整轮实验）；
4. 没有配置 key 时 ``build_from_env`` 是否干净地返回 ``None``（能退回 mock）。
"""

from __future__ import annotations

import contextlib
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from ohcobid.llm.env import get_setting, load_env_file
from ohcobid.llm.openai_compatible import OpenAICompatibleLLM, build_from_env


class _Handler(BaseHTTPRequestHandler):
    """记录收到的请求，并返回预设响应。"""

    response_body: dict = {}
    status: int = 200
    received: dict = {}

    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler 的约定命名
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        type(self).received = {
            "path": self.path,
            "authorization": self.headers.get("Authorization"),
            "payload": json.loads(raw.decode("utf-8")),
        }
        body = json.dumps(type(self).response_body).encode("utf-8")
        self.send_response(type(self).status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:  # 测试输出保持安静
        pass


@contextlib.contextmanager
def local_server(*, status: int = 200, body: dict | None = None):
    """在随机端口上起一个只服务于测试的 HTTP 服务器。"""
    _Handler.response_body = body if body is not None else {}
    _Handler.status = status
    _Handler.received = {}
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        server.server_close()


_OK_BODY = {
    "choices": [{"message": {"role": "assistant", "content": "42"}}],
    "usage": {"prompt_tokens": 17, "completion_tokens": 3},
}


# --------------------------------------------------------------------- 协议
def test_request_uses_chat_completions_with_bearer_auth():
    with local_server(body=_OK_BODY) as base_url:
        client = OpenAICompatibleLLM(api_key="test-key", base_url=base_url)
        client.complete("计算 1 + 1")

    assert _Handler.received["path"] == "/v1/chat/completions"
    assert _Handler.received["authorization"] == "Bearer test-key"
    assert _Handler.received["payload"]["model"] == "deepseek-chat"
    assert _Handler.received["payload"]["messages"][-1] == {
        "role": "user",
        "content": "计算 1 + 1",
    }


def test_system_prompt_is_sent_first():
    with local_server(body=_OK_BODY) as base_url:
        client = OpenAICompatibleLLM(api_key="k", base_url=base_url)
        client.complete("问题", system="你是评审")

    messages = _Handler.received["payload"]["messages"]
    assert messages[0] == {"role": "system", "content": "你是评审"}
    assert messages[1]["role"] == "user"


def test_temperature_defaults_to_zero_for_reproducibility():
    with local_server(body=_OK_BODY) as base_url:
        client = OpenAICompatibleLLM(api_key="k", base_url=base_url)
        client.complete("问题")

    assert _Handler.received["payload"]["temperature"] == 0.0


# --------------------------------------------------------------------- 解析
def test_response_text_and_usage_are_parsed():
    with local_server(body=_OK_BODY) as base_url:
        client = OpenAICompatibleLLM(api_key="k", base_url=base_url)
        response = client.complete("问题")

    assert response.ok is True
    assert response.text == "42"
    assert response.usage.input_tokens == 17
    assert response.usage.output_tokens == 3
    assert response.usage.total_tokens == 20


def test_missing_usage_defaults_to_zero_tokens():
    body = {"choices": [{"message": {"content": "hi"}}]}
    with local_server(body=body) as base_url:
        client = OpenAICompatibleLLM(api_key="k", base_url=base_url)
        response = client.complete("问题")

    assert response.ok is True
    assert response.usage.total_tokens == 0


# --------------------------------------------------------------------- 失败包装
def test_malformed_response_is_reported_as_error_not_raised():
    with local_server(body={"unexpected": True}) as base_url:
        client = OpenAICompatibleLLM(api_key="k", base_url=base_url, max_attempts=1)
        response = client.complete("问题")

    assert response.ok is False
    assert "choices[0].message.content" in (response.error or "")


def test_http_error_is_reported_as_error():
    with local_server(status=500, body={"error": "boom"}) as base_url:
        client = OpenAICompatibleLLM(api_key="k", base_url=base_url, max_attempts=1)
        response = client.complete("问题")

    assert response.ok is False
    assert response.text == ""


def test_error_message_does_not_leak_api_key():
    with local_server(status=401, body={"error": "unauthorized"}) as base_url:
        client = OpenAICompatibleLLM(api_key="super-secret-key", base_url=base_url, max_attempts=1)
        response = client.complete("问题")

    assert response.ok is False
    assert "super-secret-key" not in (response.error or "")


def test_empty_api_key_is_rejected():
    with pytest.raises(ValueError):
        OpenAICompatibleLLM(api_key="")


# --------------------------------------------------------------------- 凭据装载
def test_build_from_env_returns_none_without_key(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("DEEPSEEK_API_KEY=\n", encoding="utf-8")
    assert build_from_env(env_file=env_file) is None


def test_build_from_env_reads_configuration(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DEEPSEEK_API_KEY=abc\n"
        "OHCOBID_LLM_BASE_URL=https://example.invalid/v1\n"
        "OHCOBID_LLM_MODEL=my-model\n",
        encoding="utf-8",
    )
    client = build_from_env(env_file=env_file)
    assert client is not None
    assert client.model == "my-model"
    assert client.base_url == "https://example.invalid/v1"


def test_load_env_file_ignores_comments_and_blanks(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("# 注释\n\nA=1\nB = 2 \n", encoding="utf-8")
    assert load_env_file(env_file) == {"A": "1", "B": "2"}


def test_load_env_file_returns_empty_for_missing_file(tmp_path):
    assert load_env_file(tmp_path / "nope.env") == {}


def test_get_setting_prefers_environment_variable(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("KEY=from-file\n", encoding="utf-8")
    monkeypatch.setenv("KEY", "from-environment")
    assert get_setting("KEY", env_file=env_file) == "from-environment"
    monkeypatch.delenv("KEY")
    assert get_setting("KEY", env_file=env_file) == "from-file"

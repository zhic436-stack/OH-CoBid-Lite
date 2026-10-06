"""sandbox/test_port_util.py —— Worker 任务的验收测试（证据命令）。

被测对象：sandbox/port_util.py 的 get_port(config)。
需求：没有 port 键、或值为 None，用默认 8080；否则返回该端口值（字符串转 int）；
      0 是合法端口（表示由操作系统分配临时端口），必须原样返回。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from port_util import get_port          # noqa: E402


def test_missing_key_uses_default():
    assert get_port({}) == 8080


def test_none_uses_default():
    assert get_port({"port": None}) == 8080


def test_zero_is_a_legal_port():
    assert get_port({"port": 0}) == 0


def test_string_is_converted():
    assert get_port({"port": "3000"}) == 3000


def test_normal_value_passes_through():
    assert get_port({"port": 3000}) == 3000

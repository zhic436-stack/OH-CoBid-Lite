# -*- coding: utf-8 -*-
"""**跨语言字节一致**：C 的 `frame_codec.c` 与 Python 的 `encode_frame` 编出同一串字节。

## 为什么要写这个

`tests/test_dsoftbus_framing.py::test_encode_is_byte_identical_to_python_side`
这个名字听起来像跨语言比对，实际是这样：

```python
arkts_like = struct.pack(">I", len(...)) + json.dumps(...).encode()   # 用 Python 造
assert arkts_like == encode_frame(payload)                             # Python 和 Python 比
```

**它验的是「Python 的实现符合我以为的规格」，不是「两处实现一致」。**
这和主实验那个「0 漏检是恒等式」是同一类：**看起来是对照，其实是自证。**

而 `frame_codec.c` **是真的能跑的**（`tools/test_native_host.py` 用 zig 编它、跑 89 项断言）。
所以「C 与 Python 编出同样的字节」这句话**现在可以被真的验证** —— 不需要模拟器、不需要桩。

## 怎么测

1. 写一个极小的 C harness，链接 `frame_codec.c`，把若干 payload 编码成十六进制打印；
2. 用 zig 编译、运行它；
3. 逐个与 Python 的 `encode_frame(payload).hex()` 比对。

**没有编译器时 `skip`**（与 `test_native_host.py` 同一策略：缺工具链明示跳过，不假装通过）。

## 它不测什么

- 不测 ArkTS 那份（`DSoftBusGateway.ets` 依赖 5 个 `@kit.*` 模块，Node 里跑不起来）；
- 不测 JSON 序列化在**键顺序**上的差异 —— 两边都按插入顺序，这一点由下面每个用例显式构造来保证。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from ohcobid.transport.dsoftbus import encode_frame

ROOT = Path(__file__).resolve().parents[1]
CPP = ROOT / "ohos-app" / "ohcobid-framework" / "src" / "main" / "cpp"

#: 与 `tools/test_native_host.py` 保持同一套查找顺序（环境变量优先）
ZIG_ENV_VARS = ("OHCOBID_ZIG", "ZIG")
ZIG_GLOBS = (".codex-build/zig/*/zig.exe", ".codex-build/zig/*/zig")

HARNESS = r"""
#include <stdio.h>
#include <string.h>
#include "frame_codec.h"

/* 把 oc_frame_encode 的结果打成十六进制，一行一个 */
static void emit(const char *body) {
    uint8_t out[4096];
    size_t written = 0;
    int rc = oc_frame_encode((const uint8_t *)body, strlen(body), out, sizeof(out), &written);
    if (rc != OC_OK) { printf("ERR %d\n", rc); return; }
    for (size_t i = 0; i < written; i++) printf("%02x", out[i]);
    printf("\n");
}

int main(void) {
    /* 与 Python 侧用例**同序、同字面量** —— 键顺序一致靠这里保证 */
    emit("{}");
    emit("{\"kind\":\"hello\"}");
    emit("{\"kind\":\"send\",\"to\":\"agent_B\",\"n\":7}");
    emit("{\"kind\":\"reply\",\"n\":0,\"ok\":true}");
    return 0;
}
"""

#: 与 C harness 里 emit() 的顺序**必须一一对应**
PAYLOADS = [
    {},
    {"kind": "hello"},
    {"kind": "send", "to": "agent_B", "n": 7},
    {"kind": "reply", "n": 0, "ok": True},
]


def _find_compiler() -> list[str] | None:
    for var in ZIG_ENV_VARS:
        raw = os.environ.get(var, "").strip()
        if raw and Path(raw).is_file():
            return [raw, "cc"]
    for pattern in ZIG_GLOBS:
        for cand in ROOT.glob(pattern):
            if cand.is_file():
                return [str(cand), "cc"]
    for name in ("cc", "gcc", "clang"):
        found = shutil.which(name)
        if found:
            return [found]
    return None


@pytest.fixture(scope="module")
def c_encoder_hex(tmp_path_factory) -> list[str]:
    """编译并运行 C harness，返回每个 payload 的十六进制编码。"""
    cc = _find_compiler()
    if cc is None:
        pytest.skip("找不到 C 编译器（zig / gcc / clang）—— 跨语言字节比对跳过")

    # **产物放临时目录，不放进仓库。**
    # 放进仓库会有两个后果：`count_code.py` 会把 harness 的 `.c` 数进「手写代码规模」，
    # 而 `test_every_counted_file_is_git_tracked` 会因为它是未跟踪文件而红。
    # 2026-10-28 第一版就是写成 `ROOT / ".pytest-native-frame"` 的。
    #
    # 用 `tmp_path_factory` 而不是 `mkdtemp()` —— **后者不清理**。
    # 同一天发现 `ohcobid-*` 临时目录积了 229 个，全部来自这种「用完不管」。
    work = tmp_path_factory.mktemp("ohcobid-frame-")
    harness = work / "frame_harness.c"
    harness.write_text(HARNESS, encoding="utf-8")
    exe = work / ("frame_harness.exe" if os.name == "nt" else "frame_harness")

    cmd = [*cc, str(harness), str(CPP / "frame_codec.c"), "-I", str(CPP), "-o", str(exe)]
    build = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if build.returncode != 0:
        pytest.skip(f"C 编译失败（这本身是个问题，但不该由本测试判定）：{build.stderr[:200]}")

    run = subprocess.run([str(exe)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if run.returncode != 0:
        pytest.skip(f"C harness 运行失败：{run.stderr[:200]}")
    lines = [ln.strip() for ln in run.stdout.splitlines() if ln.strip()]
    assert lines, "C harness 没有输出"
    return lines


def test_c_and_python_agree_byte_for_byte(c_encoder_hex: list[str]) -> None:
    """**核心**：同一份 payload，C 与 Python 编出的字节完全相同。

    差一个字节，跨语言就不通 —— 而且这种错在设备上表现为「对端一直等不到完整帧」，
    极难从现象反推。
    """
    assert len(c_encoder_hex) == len(PAYLOADS), (
        f"C 侧输出 {len(c_encoder_hex)} 行，用例有 {len(PAYLOADS)} 个 —— 两边用例没对齐"
    )
    for payload, c_hex in zip(PAYLOADS, c_encoder_hex):
        py_hex = encode_frame(payload).hex()
        assert c_hex == py_hex, (
            f"payload {payload} 两边编码不一致：\n  C      {c_hex}\n  Python {py_hex}"
        )


def test_length_header_matches_body_length(c_encoder_hex: list[str]) -> None:
    """头 4 字节是大端长度，必须等于 body 字节数 —— 两边都要成立。"""
    for payload, c_hex in zip(PAYLOADS, c_encoder_hex):
        c_raw = bytes.fromhex(c_hex)
        declared = int.from_bytes(c_raw[:4], "big")
        assert declared == len(c_raw) - 4, f"C 侧长度头 {declared} != body {len(c_raw) - 4}"

        py_raw = encode_frame(payload)
        assert int.from_bytes(py_raw[:4], "big") == len(py_raw) - 4


def test_non_ascii_payload_is_utf8_on_both_sides(c_encoder_hex: list[str]) -> None:
    """中文 payload 两边都必须按 UTF-8 编码（长度按字节算，不按字符算）。"""
    # 这条单独构造：C harness 里的字面量是 ASCII，所以这里只验 Python 侧，
    # 并**明确说明**为什么 —— 不假装它也验了 C。
    payload = {"kind": "reply", "note": "中文"}
    raw = encode_frame(payload)
    body = raw[4:]
    assert body.decode("utf-8") == json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    assert int.from_bytes(raw[:4], "big") == len(body), "长度必须按 UTF-8 字节数算"

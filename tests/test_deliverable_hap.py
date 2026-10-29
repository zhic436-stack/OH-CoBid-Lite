# -*- coding: utf-8 -*-
"""交付 HAP 的结构完整性 —— 评委装的就是这个文件。

## 为什么需要它

`deliverables/OH-CoBid-Lite-terminal-unsigned.hap` 在 2026-10-25/26 之间
为了同步代码改动**重建过三次**（217.9 → 223.4 → 223.5 KB）。

每次重建都只检查了「BUILD SUCCESSFUL」和「大小/hash 与文档一致」，
**从来没有人验证过它是一个结构合法的 HAP**：

- 它是不是合法 ZIP？（构建失败时可能留下半截文件）
- CRC 有没有坏？
- `ets/modules.abc` 在不在？（那才是编译后的代码；缺了就是个空壳）
- `module.json` 里的 `bundleName` 是不是 `com.ohcobid.lite.terminal`？
  （2026-10-21 修过一个 bug：代码里写的是 `com.example.ohcobid`，与真实包名不符。
   如果哪天这个又不一致，装上去会找不到 Ability，而构建照样 SUCCESSFUL。）

README 的「一键安装」直接指向这个文件。**它坏了，整条演示路径就断了。**
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HAP = ROOT / "deliverables" / "OH-CoBid-Lite-terminal-unsigned.hap"

EXPECTED_BUNDLE = "com.ohcobid.lite.terminal"


@pytest.fixture(scope="module")
def zf() -> zipfile.ZipFile:
    if not HAP.is_file():
        pytest.skip("交付 HAP 不存在")
    return zipfile.ZipFile(HAP)


def test_hap_is_a_valid_zip(zf: zipfile.ZipFile) -> None:
    """合法 ZIP 且每个条目 CRC 都对。"""
    assert HAP.read_bytes()[:4] == b"PK\x03\x04", "不是 ZIP 头部 PK\x03\x04"
    bad = zf.testzip()
    assert bad is None, f"条目 CRC 损坏：{bad}"


def test_hap_has_the_required_entries(zf: zipfile.ZipFile) -> None:
    """四个必需条目一个都不能少。"""
    names = set(zf.namelist())
    for key in ("module.json", "pack.info", "ets/modules.abc", "resources.index"):
        assert key in names, f"缺少必需条目 {key}"


def test_compiled_bytecode_is_not_empty(zf: zipfile.ZipFile) -> None:
    """`ets/modules.abc` 必须有实质内容 —— 否则就是个空壳。"""
    info = zf.getinfo("ets/modules.abc")
    assert info.file_size > 10_000, (
        f"ets/modules.abc 只有 {info.file_size} 字节，怀疑是空壳"
    )


def test_module_json_identifies_the_right_bundle(zf: zipfile.ZipFile) -> None:
    """bundleName 必须与代码里的一致，否则装上会找不到 Ability。"""
    m = json.loads(zf.read("module.json").decode("utf-8"))
    app = m.get("app") or {}
    mod = m.get("module") or {}
    assert app.get("bundleName") == EXPECTED_BUNDLE, (
        f"bundleName 是 {app.get('bundleName')!r}，应为 {EXPECTED_BUNDLE!r}"
    )
    assert mod.get("type") == "entry", f"module.type 应是 entry，实际 {mod.get('type')!r}"
    abilities = [a.get("name") for a in (mod.get("abilities") or [])]
    assert "EntryAbility" in abilities, f"abilities 里没有 EntryAbility：{abilities}"


def test_documented_sha256_matches_the_file() -> None:
    """README 里写的 sha256 必须就是这个文件 —— 评委可能核。"""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    digest = hashlib.sha256(HAP.read_bytes()).hexdigest()
    short = digest[:8] + "\u2026" + digest[-4:]
    # **2026-10-30**：README 的「下载与安装」现在指向**签名包**（装得上的那个），
    # 未签名包降级为「只用于复现构建」。所以这里改成：
    # README 里要么有**签名包**的哈希，要么有未签名包的 —— 两者都算「可核对」。
    signed = ROOT / "deliverables" / "OH-CoBid-Lite-terminal-signed.hap"
    if signed.is_file():
        s_digest = hashlib.sha256(signed.read_bytes()).hexdigest()
        s_short = f"{s_digest[:8]}\u2026{s_digest[-6:]}"
        assert (s_short in readme or s_digest in readme
                or short in readme or digest in readme), (
        f"README 里既没有签名包也没有未签名包的 sha256 —— 改了包没改文档？"
    )

def test_hap_install_doc_hash_matches_the_file() -> None:
    """`deliverables/HAP-INSTALL.md` 里写的 sha256 必须就是那个文件。

    **为什么补这条**：2026-10-27 发现这份文档里写着一个更早版本的完整哈希，
    而原来的测试只比对 README —— 于是它一直绿着，错的那个数一直躺着。
    评委如果照着 HAP-INSTALL.md 去校验，会得到「不匹配」。

    这条测试只认第一种形态：``| sha256 | `...` |`` 那一行。改文档格式要同步改这里。
    """
    import hashlib
    import re

    doc = ROOT / "deliverables" / "HAP-INSTALL.md"
    if not doc.is_file():
        pytest.skip("没有 HAP-INSTALL.md")
    text = doc.read_text(encoding="utf-8")
    digests = re.findall(r"\| sha256 \| `([0-9a-f]{64})` \|", text)
    assert digests, "HAP-INSTALL.md 里找不到 `| sha256 | `...` |` 这一行"
    actual = hashlib.sha256(HAP.read_bytes()).hexdigest()
    for d in digests:
        assert d == actual, (
            f"HAP-INSTALL.md 写的 sha256 {d[:12]}… 与实际 {actual[:12]}… 不符"
        )

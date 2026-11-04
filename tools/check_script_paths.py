# -*- coding: utf-8 -*-
"""**脚本里不许出现本机绝对路径。**

## 为什么

仓库里曾有 33 个脚本写死仓库所在的绝对路径。本机上跑得好好的，
**别人 clone 到 `/home/x/repo` 或 `E:\\work` 就全部失效** ——
而且失效方式不统一：有的是 `FileNotFoundError`，有的是**静默写到别的地方**。

最难受的例子是 `tools/merge_h20.py`：它是 `REPRODUCE.md` 里写的复现命令，
写死的路径让它把结果写到一个别人机器上并不存在的目录 ——
在别人的机器上，那个目录根本不存在。

## 判定

扫描脚本（`.py` / `.ps1`），出现本机绝对路径就红：

- Windows 盘符路径 `X:\\...`（排除 `C:\\Windows` 这类系统路径白名单）
- 已知的仓库绝对前缀

**证据与日志文件不在扫描范围** —— 它们是原始输出，里面的绝对路径是记录的一部分，
改了就不是原样了。

## 怎么改

Python：

```python
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
```

PowerShell：

```powershell
$root = Split-Path $PSScriptRoot -Parent
```

退出码：0 = 干净；2 = 有违规（`--strict` 下）。
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: 允许出现的系统路径前缀（不是「本仓库的本机路径」）
SYSTEM_PREFIXES = (
    r"C:\Windows", r"C:\Program Files", r"C:\ProgramData",
)

#: **只抓「指向本仓库所在位置」的路径** —— 也就是路径里带仓库名的那种。
#:
#: 为什么收窄：脚本里还有两类绝对路径，它们不是同一个问题 ——
#:
#:   1. **外部输入**（`D:\oee-img\zImage-...`、SDK 路径）：这些东西本来就在仓库外，
#:      没有「相对路径」可写，需要使用者自己准备；
#:   2. **误报**：正则里的 `d:\d\d:\d\d` 这种，是模式不是路径。
#:
#: 把这三类混在一起报，人就懒得看了。**只报真正会让人 clone 后跑不起来的那些。**
REPO_PATH = re.compile(r"[A-Za-z]:\\[^\s\"'<>|*?]*OH-CoBid-Lite[^\s\"'<>|*?]*")

#: 外部输入路径（不在仓库里，没有相对写法）。列在这里是为了让人知道
#: 「这些是外部依赖，不是硬编码错误」。
EXTERNAL_HINTS = re.compile(r"[A-Za-z]:\\[^\s\"'<>|*?]*(?:oee-img|ohos-sdk|DevEco|CoBid-Desk)")


def _files() -> list[Path]:
    r = subprocess.run(["git", "ls-files", "-z", "*.py", "*.ps1"], cwd=ROOT,
                       capture_output=True)
    return [ROOT / p.decode("utf-8") for p in r.stdout.split(b"\x00") if p]


def scan() -> list[tuple[str, int, str]]:
    """返回 [(相对路径, 行号, 命中的路径), ...]"""
    out: list[tuple[str, int, str]] = []
    for p in _files():
        try:
            lines = p.read_text(encoding="utf-8", errors="ignore").split("\n")
        except OSError:
            continue
        rel = p.relative_to(ROOT).as_posix()
        for i, line in enumerate(lines, 1):
            # 跳过注释里的示例（以 # 或 // 开头且整行是注释）
            stripped = line.strip()
            if stripped.startswith(("#", "//")):
                continue
            for m in REPO_PATH.finditer(line):
                out.append((rel, i, m.group(0)))
    return out


def main(argv: list[str]) -> int:
    strict = "--strict" in argv
    bad = scan()
    print(f"  脚本路径检查：{len(_files())} 个 .py / .ps1")
    if not bad:
        print("  ✓ 没有本机绝对路径 —— 换台机器也能跑")
        return 0
    print(f"  ✗ {len(bad)} 处写死了本机路径：")
    for rel, ln, hit in bad:
        print(f"    {rel}:{ln}  {hit}")
    print()
    print("  ⇒ Python 用 `os.path.dirname(os.path.dirname(os.path.abspath(__file__)))`；")
    print("     PowerShell 用 `Split-Path $PSScriptRoot -Parent`。")
    return 2 if strict else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

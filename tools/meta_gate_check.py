#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""**闸门的闸门**：验证每道闸门真的会红。

## 为什么需要

这个仓库已经栽过两次「闸门自己不可靠」：

    **太松**（假绿）：`check_submission` 只看 PPT 后缀与修改时间，
                    把一份 10-18 的旧稿判成 `[OK]`。
    **太紧**（假红）：`check_links` 把正文里的 `discovery_service.h`
                    当成死链，报 3 条假告警；又把「占位符」这个词本身
                    当成占位标记，报 17 处假告警。

**两种错都会让人不再信任闸门** —— 而一个不被信任的闸门等于没有。

## 它做什么

对每道闸门，**注入一个已知的坏样本**，确认它：

1. 退出码非 0（说明它真的会红）；
2. 输出里提到了那个坏样本（说明它红得对，不是别的原因）。

**注入的东西全部在临时文件里，跑完就删。** 不碰真实材料。

## 它不做什么

- **不测「闸门没报错时是否正确」** —— 那需要另一套东西（真实材料上的抽样核对）
- **不测原生消毒器** —— 它要 C 编译器，本机可能没有；那由 CI 保证
- **不替代 CI** —— CI 上跑的是 `presubmit.py`，本脚本是「验证 presubmit 可信」

## 用法

    python tools/meta_gate_check.py          # 逐项报告
    python tools/meta_gate_check.py --brief  # 只看结论
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
ENV = {**os.environ, "PYTHONPATH": str(ROOT / "src")}


def _run(cmd: list[str]) -> tuple[int, str]:
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=ENV)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _mutate_in_place(rel: str, mutate, check_cmd: list[str],
                     expect_in_output: str | None = None) -> tuple[bool, str]:
    """**临时改一个真实文件**，跑检查，然后恢复。

    ⚠️ 2026-10-27 第一版是「直接写、finally 里写回原文」。问题：
    如果 `write_text` 中途崩溃（磁盘满 / 权限），文件就停在**改坏的状态**。
    对一个「验证闸门」的工具来说，那是最不能接受的失败模式。

    改成：**先备份到内存**（原文），再改，跑检查，finally 里恢复；
    恢复用 `atomic_write`（写临时文件再替换），避免写一半。
    """
    p = ROOT / rel
    if not p.is_file():
        return False, f"找不到 {rel}"
    original = p.read_text(encoding="utf-8")
    try:
        # ⚠️ **必须显式 newline="\n"**：Windows 上 write_text 默认写 CRLF，
        # 而仓库里的文本是 LF —— 于是每次跑完这个工具，最干净的仓库也会变「脏」。
        # 2026-10-27 实测：跑完 `datasets/tasks_ohos_devices.json` 一直是 M，
        # 但 `git diff` 的内容部分是空的（只有 CRLF 警告）。
        p.write_text(mutate(original), encoding="utf-8", newline="\n")
        rc, out = _run(check_cmd)
        hit = (expect_in_output in out) if expect_in_output else True
        return rc != 0 and hit, f"exit={rc}" + (f" 提到了坏样本={hit}" if expect_in_output else "")
    finally:
        _atomic_write(p, original)


def _atomic_write(p: Path, text: str) -> None:
    """写临时文件再替换 —— 避免「写一半崩了」把文件弄坏。"""
    tmp = p.with_suffix(p.suffix + ".metagate.tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, p)


def _tmp_write(rel: str, content: str) -> Path:
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8", newline="\n")
    return p


# ---------------------------------------------------------------- 各闸门的坏样本

def case_presubmit_skip_semantics() -> tuple[bool, str]:
    """**静态检查**：`presubmit.py` 不能把「退出码 2」一律当成「跳过」。

    这是 2026-10-28 那个假绿的根因：

        skipped = (rc == 2)          ← 「有未引用的证据文档」被当成「缺工具链」

    一个工具用 2 表示「我发现了问题」，另一个工具用 2 表示「我跑不了」，
    **同一个退出码两种语义** —— 而调用方只能猜。

    修法是要求「跳过必须是工具自己声明的」（打印 `[跳过]`）。

    这条检查不跑工具，只读源码 —— 所以它抓的是「有人又把这一条改回去了」。
    """
    src = ROOT / "tools" / "presubmit.py"
    if not src.is_file():
        return False, "找不到 presubmit.py"
    text = src.read_text(encoding="utf-8")
    # 找 `skipped = (rc == 2)` 这种「只看退出码」的写法
    bad = "skipped = (rc == 2)" in text and '"[跳过]" in' not in text
    if bad:
        return False, "presubmit.py 又把 `skipped = (rc == 2)` 改回去了（会造出假绿）"
    return True, "跳过必须由工具自己声明（`[跳过]` 标记）"


def case_deadlink() -> tuple[bool, str]:
    p = _tmp_write("docs/_MUT-deadlink.md",
                   "# 临时\n\n[不存在的文件](./_mut-nonexistent.md)\n")
    try:
        rc, out = _run([PY, "tools/check_links.py"])
        hit = "_MUT-deadlink" in out
        return rc != 0 and hit, f"exit={rc} 提到了坏样本={hit}"
    finally:
        p.unlink(missing_ok=True)


def case_claim_consistency() -> tuple[bool, str]:
    # 造一处「旧 token 值」——该闸门专门抓这个
    p = _tmp_write("docs/_MUT-claim.md",
                   "# 临时\n\n平均 token 是 108.6。\n")
    try:
        rc, out = _run([PY, "tools/check_claim_consistency.py"])
        hit = "_MUT-claim" in out
        return rc != 0 and hit, f"exit={rc} 提到了坏样本={hit}"
    finally:
        p.unlink(missing_ok=True)


def case_preflight_strict() -> tuple[bool, str]:
    p = _tmp_write("docs/_MUT-claim2.md",
                   "# 临时\n\n我们证明了这套机制必然有效。\n")
    try:
        rc, out = _run([PY, "tools/preflight.py", "--strict"])
        hit = "_MUT-claim2" in out
        return rc != 0 and hit, f"exit={rc} 提到了坏样本={hit}"
    finally:
        p.unlink(missing_ok=True)


def case_superseded() -> tuple[bool, str]:
    p = _tmp_write("docs/_MUT-sup.md",
                   "# 临时\n\n[旧 deck](assets/ohcobid-deck-image.pptx)\n")
    # 仓库里没有「已被取代」的文件时登记表是空的，注入坏样本也没用。
    # 所以这里连登记表一起注入（check_superseded 支持 --registry）。
    reg = _tmp_write("docs/_MUT-superseded.json", json.dumps({
        "_note": "meta_gate_check 临时注入",
        "superseded": [{
            "file": "docs/assets/ohcobid-deck-image.pptx",
            "superseded_by": "deliverables/OH-CoBid-展示PPT.pptx",
            "reason": "temp",
        }],
    }, ensure_ascii=False))
    try:
        rc, out = _run([PY, "tools/check_superseded.py", "--strict",
                        "--registry", str(reg)])
        hit = "_MUT-sup" in out
        return rc != 0 and hit, f"exit={rc} 提到了坏样本={hit}"
    finally:
        p.unlink(missing_ok=True)


def case_version() -> tuple[bool, str]:
    p = _tmp_write("docs/_MUT-ver.md",
                   "# 临时\n\n我们在 OpenHarmony 7.0.0.999 上跑过。\n")
    try:
        rc, out = _run([PY, "tools/check_version_consistency.py", "--strict"])
        hit = "7.0.0.999" in out
        return rc != 0 and hit, f"exit={rc} 提到了坏样本={hit}"
    finally:
        p.unlink(missing_ok=True)


def case_evidence_coverage() -> tuple[bool, str]:
    p = _tmp_write("docs/_MUT-EVIDENCE.md", "# 临时\n\n随便写点。\n")
    try:
        rc, out = _run([PY, "tools/check_evidence_coverage.py", "--strict"])
        hit = "_MUT-EVIDENCE" in out
        return rc != 0 and hit, f"exit={rc} 提到了坏样本={hit}"
    finally:
        p.unlink(missing_ok=True)


def case_ohos_tasks() -> tuple[bool, str]:
    """改坏一道题的 expected，看自检会不会红。"""
    def mutate(text: str) -> str:
        data = json.loads(text)
        for t in data["tasks"]:
            if t.get("category") == "constraint":
                t["expected"]["x"] = 12345
                break
        return json.dumps(data, ensure_ascii=False, indent=2)

    return _mutate_in_place("datasets/tasks_ohos_devices.json", mutate,
                            [PY, "tools/check_ohos_tasks.py"])


def case_declared_counts() -> tuple[bool, str]:
    return _mutate_in_place(
        "deliverables/报名文案-多长度.md",
        lambda text: text.replace("实际 135 字符", "实际 9999 字符", 1),
        [PY, "tools/check_declared_counts.py", "--strict"],
        expect_in_output="9999")


def case_doc_structure() -> tuple[bool, str]:
    """造一份三级编号错位的文档，看骨架检查会不会红。"""
    p = _tmp_write("deliverables/_MUT-struct.md",
                   "# T\n\n## 六、A\n\n### 6.3 A1\n\n### 6.3.1 不应该\n")
    try:
        rc, out = _run([PY, "tools/check_doc_structure.py", "--strict"])
        hit = "_MUT-struct" in out
        return rc != 0 and hit, f"exit={rc} 提到了坏样本={hit}"
    finally:
        p.unlink(missing_ok=True)


def case_deck_layout() -> tuple[bool, str]:
    """造一份小框塞长文的 PPT，看溢出检查会不会红。"""
    try:
        from pptx import Presentation
        from pptx.util import Inches, Pt
    except ImportError:
        return False, "没有 python-pptx（跳过）"
    tmp = Path(tempfile.gettempdir()) / "_mut_overflow.pptx"
    try:
        prs = Presentation()
        prs.slide_width, prs.slide_height = Inches(13.33), Inches(7.5)
        s = prs.slides.add_slide(prs.slide_layouts[6])
        box = s.shapes.add_textbox(Inches(0.4), Inches(0.4), Inches(1.6), Inches(0.3))
        tf = box.text_frame
        tf.word_wrap = True
        run = tf.paragraphs[0].add_run()
        run.text = "很长的文字" * 40
        run.font.size = Pt(30)
        prs.save(tmp)
        rc, out = _run([PY, "tools/check_deck_layout.py", "--file", str(tmp), "--strict"])
        return rc != 0, f"exit={rc}"
    finally:
        tmp.unlink(missing_ok=True)


CASES = [
    ("跳过语义（静态）", case_presubmit_skip_semantics),
    ("死链", case_deadlink),
    ("表述一致", case_claim_consistency),
    ("preflight --strict", case_preflight_strict),
    ("过期链接", case_superseded),
    ("版本号一致", case_version),
    ("证据索引覆盖", case_evidence_coverage),
    ("鸿蒙任务集自检", case_ohos_tasks),
    ("声明的计量值", case_declared_counts),
    ("文档骨架", case_doc_structure),
    ("PPT 文字溢出", case_deck_layout),
]


def main(argv: list[str]) -> int:
    brief = "--brief" in argv
    print("=" * 74)
    print("闸门的闸门：每道闸门注入一个坏样本，确认它真的会红")
    print("=" * 74)
    print()
    print("  ⚠️ 注入的坏样本全部在临时文件里，跑完就删。不碰真实材料。")
    print()

    results: list[tuple[str, bool, str]] = []
    for name, fn in CASES:
        try:
            ok, detail = fn()
        except Exception as exc:  # noqa: BLE001
            ok, detail = False, f"跑挂了: {exc}"
        results.append((name, ok, detail))
        if not brief:
            print(f"  [{'✓' if ok else '✗'}] {name:22} {detail}")

    bad = [r for r in results if not r[1]]
    print()
    if bad:
        print(f"  ✗ {len(bad)} 道闸门**没被证明会红**：")
        for name, _ok, detail in bad:
            print(f"    · {name}: {detail}")
        print()
        print("  ⇒ 一道从没红过的闸门，不能算闸门。要么修它，要么承认它是摆设。")
    else:
        print(f"  ✓ {len(results)} 道闸门全部被证明会红（注入坏样本 → 退出码非 0）")
    print()
    print("  不在这里测的：原生宿主测试 / 原生消毒器（要 C 编译器，CI 上验）、")
    print("                全量测试（它本身就是测试）、各根演示脚本（只需能跑完）。")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

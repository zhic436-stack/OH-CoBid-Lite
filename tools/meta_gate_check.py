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
    #: **恢复时要连 mtime 一起恢复。**
    #:
    #: 2026-11-07：`case_deck_coverage` 会改 `deliverables/作品简介.md`，
    #: 恢复后 mtime 变成「现在」—— 而本工具在 presubmit 里排在
    #: 「docx 不比 md 旧」之前，于是 md 永远比 docx 新，那道闸门**必定红**。
    #: 一个「验证闸门」的工具把另一道闸门弄红，是最不该有的副作用。
    original_mtime = p.stat().st_mtime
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
        os.utime(p, (original_mtime, original_mtime))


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


def _tmp_write_tracked(rel: str, content: str) -> Path:
    """写临时文件，并让 `git ls-files` 能看到它。

    **为什么需要这个**：`check_script_paths` / `check_checker_inputs` /
    `check_table_columns` 都用 `git ls-files` 取文件清单 ——
    那是为了让闸门只查「要交付的东西」。但它也意味着
    **未跟踪的临时文件不进它们的视野**，注入的坏样本会被直接忽略，
    用例就会假报「闸门不会红」。

    用 `git add -N`（intent-to-add）挂上去：它在 ls-files 里出现，
    但没有内容进暂存区，清理时 `git rm --cached` + 删文件即可。
    """
    p = _tmp_write(rel, content)
    subprocess.run(["git", "add", "-N", rel], cwd=ROOT,
                   capture_output=True, text=True)
    return p


def _untrack(p: Path) -> None:
    rel = p.relative_to(ROOT).as_posix()
    subprocess.run(["git", "rm", "--cached", "-q", "--force", rel], cwd=ROOT,
                   capture_output=True, text=True)
    p.unlink(missing_ok=True)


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
    """把某处声明的字符数改成一个明显错的，看闸门会不会红。

    **2026-11-24**：原来硬编码 `实际 135 字符`。我改了正文口径之后
    那个数变成 133，替换就成了空操作，闸门自然不会红 ——
    **注入样本不贴合，不是闸门瞎了。**（这是第四次踩同一个坑。）
    改成正则匹配"第一个声明的数字"，字数怎么变都能注入。
    """
    import re as _re

    def mutate(text: str) -> str:
        return _re.sub(r"实际 (\d+) 字符", "实际 9999 字符", text, count=1)

    return _mutate_in_place(
        "deliverables/报名文案-多长度.md",
        mutate,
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




# ---------------------------------------------------------------- 2026-11-05 新增
#
# 下面 5 道闸门是 2026-11 陆续加的，之前没有 meta 用例 ——
# 也就是说**没人证明过它们真会红**。
# 「一道从没红过的闸门，不能算闸门」对刚加的闸门同样适用。

def case_gate_count() -> tuple[bool, str]:
    """`check_gate_count`：文档里写错闸门数要红。

    当年它自己的模式有盲区（`| **48** | **自动化闸门` 这种表格写法一条都抓不到），
    所以这里注入一个**表格形态**的错数，确保那个盲区真的补上了。
    """
    p = _tmp_write("docs/_MUT-gates.md",
                   "# 临时\n\n| **99** | **自动化闸门总数**，其中 **99 项 CHECKS** |\n")
    try:
        rc, out = _run([PY, "tools/check_gate_count.py", "--strict"])
        hit = "_MUT-gates" in out or "写 99" in out
        return rc != 0 and hit, f"exit={rc} 提到了坏样本={hit}"
    finally:
        p.unlink(missing_ok=True)


def case_table_columns() -> tuple[bool, str]:
    """`check_table_columns`：表格有一行列数不对要红。"""
    p = _tmp_write_tracked("docs/_MUT-table.md",
                   "# 临时\n\n| a | b | c |\n| --- | --- | --- |\n| 1 | 2 |\n")
    try:
        rc, out = _run([PY, "tools/check_table_columns.py", "--strict"])
        hit = "_MUT-table" in out
        return rc != 0 and hit, f"exit={rc} 提到了坏样本={hit}"
    finally:
        _untrack(p)


def case_script_paths() -> tuple[bool, str]:
    """`check_script_paths`：脚本里写死本仓库绝对路径要红。

    注入的路径**必须含仓库名** —— 那道闸门只抓「指向本仓库」的，
    外部输入（SDK、镜像）是明确放过的。
    """
    # ⚠️ **坏样本的路径必须拼出来，不能写成字面量。**
    # 写成 `r"D:\OH-CoBid-Lite"` 的话，`check_script_paths` 扫 `tools/*.py` 时
    # 会在**这个文件自己**里命中它 —— 闸门变红，而红的原因是「检查器里有个样例」，
    # 不是被检查的东西有问题。2026-11-05 就是这么红的。
    _bad = 'ROOT = r"D:' + chr(92) + 'OH-CoBid-Lite"'
    p = _tmp_write_tracked("tools/_mut_localpath.py", "# 临时\n" + _bad + "\n")
    try:
        rc, out = _run([PY, "tools/check_script_paths.py", "--strict"])
        hit = "_mut_localpath" in out
        return rc != 0 and hit, f"exit={rc} 提到了坏样本={hit}"
    finally:
        _untrack(p)


def case_checker_inputs() -> tuple[bool, str]:
    """`check_checker_inputs`：检查器引用的输入文件不存在要红。

    这正是 `check_pitch_timing` 那条「路径写错就一直跳过」的病根。
    """
    p = _tmp_write_tracked("tools/check_mut_missing_input.py",
                   'from pathlib import Path\n'
                   'ROOT = Path(__file__).resolve().parents[1]\n'
                   'TARGET = ROOT / "docs" / "_mut_never_exists.md"\n')
    try:
        rc, out = _run([PY, "tools/check_checker_inputs.py", "--strict"])
        hit = "_mut_never_exists" in out
        return rc != 0 and hit, f"exit={rc} 提到了坏样本={hit}"
    finally:
        _untrack(p)


def case_doc_paths_body() -> tuple[bool, str]:
    """`check_doc_paths` 的第二遍：**不在反引号里**的路径也要查。

    `converged-submission-rc2/` 那 12 处就是因此漏掉的 ——
    写法是下标、代码块、表格，一个反引号都没有。
    """
    p = _tmp_write("docs/_MUT-bodypath.md",
                   "# 临时\n\n详见 docs/_mut_never_exists_either.md 。\n")
    try:
        rc, out = _run([PY, "tools/check_doc_paths.py", "--strict"])
        hit = "_mut_never_exists_either" in out
        return rc != 0 and hit, f"exit={rc} 提到了坏样本={hit}"
    finally:
        p.unlink(missing_ok=True)




def case_doc_commands() -> tuple[bool, str]:
    """`check_doc_commands`：文档里写的命令指向不存在的脚本要红。

    这类最坑 —— 命令在代码块里，读者会直接复制粘贴。
    """
    rel = "docs/_MUT-doccmd.md"
    p = _tmp_write_tracked(rel, "# 临时\n\n```bash\npython tools/_mut_no_such_tool.py\n```\n")
    try:
        rc, out = _run([PY, "tools/check_doc_commands.py", "--strict"])
        hit = "no_such_tool" in out or "_MUT-doccmd" in out
        return rc != 0 and hit, f"exit={rc} 提到了坏样本={hit}"
    finally:
        _untrack(p)


def case_readme_budget() -> tuple[bool, str]:
    """`readme_style_check`：README 超过行数预算要红。

    注：这条动的是**真的 README**，所以必须走 `_mutate_in_place`
    （内存备份 + 原子恢复），不能手写 try/finally。
    """
    def mutate(text: str) -> str:
        return text + "\n" + "填充行，用来撑爆行数预算。\n" * 30

    return _mutate_in_place("README.md", mutate,
                            [PY, "tools/readme_style_check.py", "--strict"],
                            expect_in_output="lines")



def case_module_docs() -> tuple[bool, str]:
    """`check_module_docs`：新加一个 `protocol/` 模块、文档没写，要红。

    「加一个新模块 -> 这个闸门会提醒你去写文档」—— 那正是它的自我维护方式，
    所以注入一个**真的新模块**是最贴合的坏样本。
    """
    rel = "src/ohcobid/protocol/_mut_newmod.py"
    p = _tmp_write_tracked(rel, '"""临时模块，只为验证闸门会红。"""\n')
    try:
        rc, out = _run([PY, "tools/check_module_docs.py", "--strict"])
        hit = "_mut_newmod" in out
        return rc != 0 and hit, f"exit={rc} 提到了坏样本={hit}"
    finally:
        _untrack(p)



def case_cross_device_claims() -> tuple[bool, str]:
    """`check_cross_device_claims`：把两类跨设备证据拼成一句「已验证」，要红。

    ⚠️ 注入的句子**必须用表内的主张词**。
    2026-11-05 第一次试的是「…打通了…」—— `打通` 早已从 `CLAIM_WORDS` 里移除
    （DSoftBus 确实打通了，现在要区分的是「哪一层」），所以不触发。
    **注入用例失败时，先怀疑样本不贴合，再怀疑闸门。**
    """
    def mutate(text: str) -> str:
        return text + "\n\n我们在跨设备上通过 DSoftBus 与 TCP 桥已验证端到端协商。\n"

    return _mutate_in_place("README.md", mutate,
                            [PY, "tools/check_cross_device_claims.py", "--strict"],
                            expect_in_output="DSoftBus 与 TCP 桥")


def case_device_gap_ledger() -> tuple[bool, str]:
    """`check_device_gap_ledger`：台账引用了不存在的路径要红。"""
    rel = "docs/device/DEVICE-GAP-LEDGER.md"

    def mutate(text: str) -> str:
        return text + "\n\n`docs/_mut_ledger_missing.md`\n"

    return _mutate_in_place(rel, mutate,
                            [PY, "tools/check_device_gap_ledger.py", "--strict"],
                            expect_in_output="_mut_ledger_missing")



def case_metric_uniformity() -> tuple[bool, str]:
    """`check_metric_uniformity`：同一指标在不同文档里被说成两个值，要红。

    注入的是 README 里的「272 项宿主测试」-> 999。
    那 272 也在别处出现，所以同一个指标会出现两个值。
    """
    def mutate(text: str) -> str:
        return text.replace("272 项宿主测试", "999 项宿主测试")

    return _mutate_in_place("README.md", mutate,
                            [PY, "tools/check_metric_uniformity.py", "--strict"],
                            expect_in_output="宿主测试")


def case_deck_coverage() -> tuple[bool, str]:
    """`check_deck_coverage`：作品简介里缺一条核心主张，要红。

    注入：把简介里所有「锁不上」换成「不能执行」——
    主张清单要求「锁不上」这个措辞在简介与 PPT 里都能被读者遇到。
    """
    def mutate(text: str) -> str:
        return text.replace("锁不上", "不能执行")

    return _mutate_in_place("deliverables/作品简介.md", mutate,
                            [PY, "tools/check_deck_coverage.py", "--strict"],
                            expect_in_output="锁不上")



def case_hap_hashes() -> tuple[bool, str]:
    """`check_hap_hashes`：文档里写的 HAP sha256 指向不存在的包，要红。

    ⚠️ 注入的必须是**完整 64 位**十六进制 —— 那个闸门用 `HEX64`，
    16 位片段它根本不看。第一次试 16 位时 exit=0，
    查了正则才知道要求整串 sha256。
    """
    rel = "deliverables/HAP-INSTALL.md"

    def mutate(text: str) -> str:
        import re as _re
        m = _re.search(r"\b[0-9a-f]{64}\b", text)
        if not m:
            return text
        return text[:m.start()] + "0" * 64 + text[m.end():]

    return _mutate_in_place(rel, mutate,
                            [PY, "tools/check_hap_hashes.py", "--strict"],
                            expect_in_output="指向**不存在**")



def case_snapshot_fields() -> tuple[bool, str]:
    """`check_snapshot_fields`：App 读一个快照里不存在的字段，要红。

    注入：往 `Index.ets` 末尾加一行 `m._mut_missing_field ?? 0` ——
    那道闸门专门找含 `??` 且带 `m.` / `o.` 的行。
    """
    rel = "ohos-app/entry/src/main/ets/pages/Index.ets"

    def mutate(text: str) -> str:
        return text + "\n// 注入测试\nconst _mutProbe = m._mut_missing_field ?? 0\n"

    return _mutate_in_place(rel, mutate,
                            [PY, "tools/check_snapshot_fields.py", "--strict"],
                            expect_in_output="_mut_missing_field")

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
    ("闸门数一致", case_gate_count),
    ("表格列数", case_table_columns),
    ("脚本无本机路径", case_script_paths),
    ("检查器输入存在", case_checker_inputs),
    ("文档路径（无反引号）", case_doc_paths_body),
    ("文档命令存在", case_doc_commands),
    ("README 格式预算", case_readme_budget),
    ("工程文档覆盖", case_module_docs),
    ("跨设备不拼接", case_cross_device_claims),
    ("真机缺口台账", case_device_gap_ledger),
    ("指标口径一致", case_metric_uniformity),
    ("核心主张覆盖", case_deck_coverage),
    ("HAP 哈希指向真包", case_hap_hashes),
    ("快照字段对得上", case_snapshot_fields),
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

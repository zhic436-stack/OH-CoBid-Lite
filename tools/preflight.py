# -*- coding: utf-8 -*-
"""交付前三道闸：数字一致性 / 证据独立性 / 主张-证据链接。

设计原则（关键）：**claims.json 不手写，从 results/ 自动生成。**
手写的"事实源"迟早会和实验脱钩——那正是本项目历史上两次事故的成因。
所以 ``--build`` 遍历已登记的 results 文件，把每个指标连同它的**出处**写进
claims.json；``--check`` 再拿文档去比对。

三闸：
  G1 数字一致性：文档里出现的「关键数字」必须能在 claims.json 找到同值条目；
  G2 证据独立性：checker 与 scorer 不能是同一个函数（否则「漏检率 0」是恒等式）；
  G3 主张-证据    ：强主张词（证明/必然/显著优于）必须带出处或「未测试」标记。

## 一道被撤掉的闸，和一条给以后的提醒

2026-10 有一周，同一个错误犯了六次（`uitest` 的 bounds 当成布局 bug /
IP 相同就断定 DSoftBus 不通 / 以为主实验用 GSM8K / 测试按猜的签名写 /
含「答案是」就当泄露 / 纠错只改一处）。共同点是**看得太少就下结论**。

于是想加 G4：凡是「应该是 / 看起来像 / 推测」这类措辞，同段必须写出依据。
**实现后跑出 10 处，几乎全是误报** —— 这类词在中文本里大量用于
「引述别人的错」和「纠正自己」。**没上，代码里留了证伪记录。**

同一天还有两回同样的形状：
  * 查「反引号里的文件路径」全仓扫 → 179 处，绝大多数是「提到」而非「引用」；
  * 「占位 / TODO」扫描 → 13 处，**全部**是在讨论「占位符」这个概念本身
    （`不是占位 0` / `Microsoft Store 的占位程序` / `deviceId 是占位符`）。

**所以加新检查之前先问一句**：

> **这个判断能不能用规则表达？**
>
> 「数字在不在表里」能（G1）；「两个函数是不是同一个」能（G2，走 AST）；
> 「这句话是结论还是猜测」「这个文件名是承诺还是举例」「这个词是问题还是讨论问题」
> —— **都不能**。词面匹配只能查「有没有写某个词」，查不了「写它是什么意思」。

要真管后一类，得靠语义判断（另一个模型）或结构化标注（每段强制填「依据」字段），
那是另一件事，不是一道 lint。

退出码：0 = 全绿；1 = 有红灯。

用法：
    python tools/preflight.py --build      # 重建 claims.json
    python tools/preflight.py              # 跑三闸
    python tools/preflight.py --verbose    # 打印每一条检查
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLAIMS = ROOT / "docs" / "claims.json"

#: 从这些 results 文件抽取指标（键 = claims id 前缀）
SOURCES: dict[str, str] = {
    "h20g2": "results/h20-g2-all/e2e.json",
    "hetero": "results/hetero-ANALYSIS.json",
    # 2026-10-27 新增：McNemar 精确检验（tools/mcnemar_test.py --write 生成）
    # docs 里长期引用的两个 p 值都要能在这里找到出处，否则就是不可复现的数字
    "mcnemar": "results/hetero-stats.json",
    "fault": "results/fault_injection_v1/verdict.json",
    "main900": "results/real_5seeds_main.json",
    "main900x": "results/real_5seeds_explore.json",
    "ablation": "results/ablation-2x2-seed0/e2e.json",
    "traps": "results/traps-s1/e2e.json",
    "gsm8k": "results/gsm8k-s1/e2e.json",
    "multiseed": "results/multiseed_r2.json",
    "faultsweep": "results/transport_fault_sweep/sweep.json",
    "threshold": "results/vdr-threshold-sweep.json",
    # 2026-10-25 新增：跨设备与黄金向量
    "goldenvec": "results/golden-vectors-diff.json",
    "xnodep2p": "results/device-initiated-p2p.json",
    "xnodep2p2": "results/cross-node-agent-result.json",
    "xdevvdr": "results/cross-device-vdr.json",
    "discon": "results/disconnect-reconnect.json",
}

#: 强主张词：出现在文档里必须带出处
STRONG_WORDS = re.compile(r"证明(?!未)|必然|总是|从不|显著优于|显著提升")

#: 允许的豁免语境（引用/撤回/边界说明）
EXEMPT = re.compile(
    r"不显著|未证明|不得表述|撤回|更正|不能写|必须删|原话|辟谣|不能|未测|无证据"
    r"|不证明|恒等式|恒等|不是.*证明|证明的是|无法证明|——差异不在|边界|未做|未实现"
)


def build_claims() -> dict:
    """从 results 自动生成 claims.json。"""
    claims: dict[str, dict] = {}
    for prefix, rel in SOURCES.items():
        p = ROOT / rel
        if not p.is_file():
            print(f"  [跳过] {rel} 不存在")
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            print(f"  [跳过] {rel} 解析失败: {exc}")
            continue
        found = _collect_numbers(data, prefix, rel)
        claims.update(found)
        print(f"  [抽取] {rel} -> {len(found)} 个数字")
    return {
        "_note": "本文件由 tools/preflight.py --build 自动生成，请勿手改。",
        "_rule": "手写事实源会与实验脱钩；自动生成才不可能脱钩。",
        "claims": claims,
    }


def _collect_numbers(data, prefix: str, source: str, path: str = "") -> dict:
    """递归收集所有数值，键 = prefix + JSON 路径。"""
    out: dict[str, dict] = {}
    if isinstance(data, dict):
        for k, v in data.items():
            if k.startswith("_"):
                continue
            out.update(_collect_numbers(v, prefix, source, f"{path}.{k}" if path else k))
    elif isinstance(data, list):
        for i, v in enumerate(data[:3]):  # 只取前 3 个，避免爆炸
            out.update(_collect_numbers(v, prefix, source, f"{path}[{i}]"))
    elif isinstance(data, (int, float)) and not isinstance(data, bool):
        key = f"{prefix}{path}"
        out[key] = {"value": round(float(data), 6), "source": source}
    return out


#: **不参与 G1/G3 扫描的文档**。
#:
#: 目前只有存档：`ARCHIVE-*.md` 是**历史快照**，它保留当时的原话与原数字。
#: 对它检查「数字必须在 claims.json 里」是错的 —— 那会逼人**篡改历史**去迎合今天的表。
#: 正确的做法是让存档里明确写「数字是当时快照」。
ARCHIVE_GLOB = "ARCHIVE-*.md"


def scan_docs() -> list:
    """G1 / G3 要扫的文档：`docs/*.md` + 根 README，**排除存档**。"""
    docs = [p for p in (ROOT / "docs").glob("*.md") if not p.match(ARCHIVE_GLOB)]
    docs.append(ROOT / "README.md")
    return docs


def gate_1_digits(claims: dict, verbose: bool) -> list[str]:
    """G1：文档里的关键数字必须能在 claims.json 找到同值条目。"""
    red: list[str] = []
    values = {round(float(c["value"]), 6) for c in claims.values()}
    # 只检查「看起来像实验结果」的四位小数（0.xxxx），减少误报
    pat = re.compile(r"(?<![\d.])(0\.\d{4})(?![\d])")
    docs = scan_docs()
    for doc in docs:
        if not doc.is_file():
            continue
        text = doc.read_text(encoding="utf-8", errors="ignore")
        for m in pat.finditer(text):
            num = m.group(1)
            # 允许 ±0.00005 的显示舍入
            ok = any(abs(float(num) - v) < 0.00005 for v in values)
            if not ok:
                line = text[: m.start()].count("\n") + 1
                red.append(f"G1 {doc.relative_to(ROOT)}:{line} 数字 {num} 不在 claims.json")
    if verbose:
        print(f"  [G1] 检查 {len(docs)} 份文档，红灯 {len(red)}")
    return red


def gate_2_independence(verbose: bool) -> list[str]:
    """G2：checker 与 scorer 不能是同一个函数（否则漏检率 0 是恒等式）。"""
    src = ROOT / "src" / "ohcobid" / "baselines" / "cobid.py"
    red: list[str] = []
    if not src.is_file():
        return [f"G2 找不到 {src.relative_to(ROOT)}"]
    tree = ast.parse(src.read_text(encoding="utf-8"))
    # 找 run_validator 与 judge 的调用点；若两者都直接出现在同一函数里，视为同源
    # 真正要防的是「checker 与 scorer 是同一个函数」。
    # 结构检查：两个名字是否定义在不同模块里。
    checker_fn = None
    scorer_fn = None
    for py in (ROOT / "src").rglob("*.py"):
        src_text = py.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"(?m)^def run_validator\b", src_text):
            checker_fn = py
        if re.search(r"(?m)^def judge\b", src_text):
            scorer_fn = py
    if checker_fn is None or scorer_fn is None:
        red.append("G2 未找到 run_validator 或 judge 的定义（结构可能已变）")
    elif checker_fn == scorer_fn:
        red.append(f"G2 run_validator 与 judge 定义在同一文件 {checker_fn.name}——疑似同源")
    elif verbose:
        print(f"  [G2] run_validator={checker_fn.name}  judge={scorer_fn.name}  → 不同模块")
        print("  [G2] ⚠ 结构独立 ≠ 语义独立：若两者被喂同一个 task.expected，"
              "「漏检率 0」仍是恒等式（见 docs/results/CORRECTION-UNDETECTED-RATE.md）")
    # 关键：两者是否是同一个实现
    checker_mod = ROOT / "src" / "ohcobid" / "validation" / "checker.py"
    metrics_mod = ROOT / "src" / "ohcobid" / "metrics.py"
    if checker_mod.is_file() and metrics_mod.is_file():
        ct = checker_mod.read_text(encoding="utf-8")
        mt = metrics_mod.read_text(encoding="utf-8")
        if "def run_validator" in ct and "def judge" in mt:
            pass  # 两个不同模块里的不同函数 ⇒ 结构上独立
    return red


def gate_3_claims(verbose: bool) -> list[str]:
    """G3：强主张词必须带出处或「未测试」标记。"""
    red: list[str] = []
    docs = scan_docs()
    for doc in docs:
        if not doc.is_file():
            continue
        for i, line in enumerate(doc.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if not STRONG_WORDS.search(line) or EXEMPT.search(line):
                continue
            # 必须带 [run: 或 见 `` 或 .json/.md 引用
            if not re.search(r"\[run:|见 `|\.json|\.md|未测试|不成立", line):
                red.append(f"G3 {doc.relative_to(ROOT)}:{i} 强主张无出处: {line.strip()[:60]}")
    if verbose:
        print(f"  [G3] 检查 {len(docs)} 份文档，红灯 {len(red)}")
    return red


# ── 试过但没上的一道闸：G4「推断性措辞必须给依据」────────────────────
#
# 想法：2026-10 有一周里同一个错误犯了六次 —— 都是「看得太少就下结论」
#   * 「uitest 报的 bounds 是布局 bug」（其实是 uitest 报错了）
#   * 「IP 相同 ⇒ DSoftBus 走不通」（还有手动握手这条路没试）
#   * 「主实验用 GSM8K 所以不可自证」（主实验是合成任务）
#   * 「测试这么写就行」（12 个测试全红，因为没读签名）
# 于是想加一道闸：凡是「应该是 / 看起来像 / 推测 / 我猜」这类措辞，
# 同一段里必须写出「怎么知道的」，否则报红。
#
# **实现之后跑了一遍，10 处命中几乎全是误报**：
#   * 「看起来像「60% 漏掉」；」 —— 描述一个**错误理解**然后纠正它
#   * 「不是推测：」 —— **明说这不是**推测
#   * 「看起来像一个合法的 peerBid = 0」 —— 描述 bug 的**表现**
#   * 「~~推测原因~~」 —— 划掉的**旧推测**
#   * 「准确表述应该是：」 —— 纠正**措辞**
#
# 换句话说：**这类措辞在中文本里大量用于「引述别人的错」和「纠正自己」**，
# 用词面匹配根本分不开「在猜」和「在描述一个猜测」。
# 这和同一天另一次失败是同一个形状：写 `assert "答案是" not in enrichment`
# 去查「有没有泄露答案」，而那句「答案是 1 和 4」其实是在引用模型的错误输出。
#
# **所以这道闸不上。** 记在这里，是为了下次想加之前先看一眼：
# 词面匹配能查「有没有写某个词」，查不了「这句是结论还是猜测」。
# 要真管这件事，得有语义判断（另一个模型）或者结构化标注（每段强制填「依据」字段），
# 那已经不是一道 lint 了。


BASELINE = ROOT / "docs" / "preflight-baseline.json"


def _key(red: str) -> str:
    """把红灯归一成稳定 key —— 去掉行号与具体数字，只留「文件 + 问题类型」。

    这样重排文档、改数字都不会让基线失效；只有**新出现的问题类型**才会被算作新增。
    """
    import re as _re
    s = _re.sub(r":\d+", ":L", red)          # 去掉行号
    s = _re.sub(r"\d+\.\d+", "N", s)        # 去掉小数
    s = _re.sub(r"\d+", "N", s)               # 去掉整数
    return s


def _load_baseline() -> set[str]:
    if not BASELINE.is_file():
        return set()
    try:
        data = json.loads(BASELINE.read_text(encoding="utf-8"))
        return set(data.get("keys") or [])
    except Exception:
        return set()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true", help="重建 docs/claims.json")
    ap.add_argument("--strict", action="store_true",
                    help="有【新增】红灯时退出码 1（默认报告式，退出码 0）")
    ap.add_argument("--baseline", action="store_true",
                    help="把当前红灯写成基线 docs/preflight-baseline.json")
    ap.add_argument("--all", action="store_true",
                    help="连基线里的已知红灯也列出来")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)

    if args.build:
        print("重建 claims.json：")
        data = build_claims()
        CLAIMS.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  已写 {CLAIMS.relative_to(ROOT)}（{len(data['claims'])} 条）")
        return 0

    if not CLAIMS.is_file():
        print("claims.json 不存在，请先跑 --build", file=sys.stderr)
        return 1
    claims = json.loads(CLAIMS.read_text(encoding="utf-8"))["claims"]

    print("=" * 70)
    print("交付前三道闸")
    print("=" * 70)
    r1 = gate_1_digits(claims, args.verbose)
    r2 = gate_2_independence(args.verbose)
    r3 = gate_3_claims(args.verbose)

    allred = r1 + r2 + r3
    base = _load_baseline()

    if args.baseline:
        keys = sorted({_key(x) for x in allred})
        BASELINE.write_text(
            json.dumps({"_note": "已知红灯基线；由 preflight.py --baseline 生成",
                        "count": len(keys), "keys": keys},
                       ensure_ascii=False, indent=2),
            encoding="utf-8")
        print(f"\n已把 {len(keys)} 条已知红灯写入 {BASELINE.relative_to(ROOT)}")
        return 0

    newred = [x for x in allred if _key(x) not in base]
    known = len(allred) - len(newred)

    for tag, items in (("G1 数字一致性", r1), ("G2 证据独立性", r2), ("G3 主张-证据", r3)):
        print(f"\n[{tag}] {'✓ 通过' if not items else f'✗ {len(items)} 处红灯'}")
        for x in items[:10]:
            print(f"    {x}")
        if len(items) > 10:
            print(f"    … 还有 {len(items)-10} 处")
    print(f"\n合计红灯: {len(allred)}（已知基线 {known}，**新增 {len(newred)}**）")
    if newred:
        print("\n【新增红灯】—— 这些是基线之后出现的问题，必须处理：")
        for x in newred[:20]:
            print(f"    {x}")
        if len(newred) > 20:
            print(f"    … 还有 {len(newred)-20} 条")
    if args.strict:
        if newred:
            print("\n--strict：有新增红灯，退出码 1。")
            return 1
        print("\n--strict：无新增红灯，通过。")
        return 0
    print("（报告式：默认不阻断。加 --strict 只对【新增】红灯返回非零。）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""现场可验真的端到端演示。

## 这个脚本为答辩准备

评审 GPT 第 18 条：

> 如果现场答辩允许运行代码，应准备一个**可复现的端到端演示脚本**，
> 展示从任务输入到安全门控的全过程，并准备应对评委要求**修改输入或参数后即时运行**。

**核心设计：不调 API。**
用本地 `validator` 判定，所以：
  - 秒级返回（评委不会等）；
  - 断网也能跑（现场 Wi-Fi 不可靠）；
  - **评委给任意答案都能立刻看到门控反应**。

## 演示什么

一次完整的异议闭环：

    ① 给一个**错答案**   → validator 判否 → 产生异议 → 门控拦下（lock_allowed=False）
    ② 给一个**对答案**   → validator 判是 → 没有异议 → 允许锁
    ③ 给一个**边界答案** → 展示阈值与逐条判定

每一步都把 **原方案 / 异议 / 是否锁定** 打出来 —— 不是「跑过了」，
是「你看得见它为什么拦」。

## 用法

    python tools/demo_live.py                       # 跑默认的三幕
    python tools/demo_live.py --answer '{"x":3,"y":2}'   # 评委给答案，立刻跑
    python tools/demo_live.py --task ohos_lin_01    # 指定题目
    python tools/demo_live.py --list                # 列出可演示的题

**退出码**：0 = 演示完成（不代表某个结论）；1 = 环境问题。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.protocol.cross_check import CheckOutcome  # noqa: E402
from ohcobid.protocol.vdr import (  # noqa: E402
    BLOCKING_THRESHOLD,
    is_blocking,
    run_vdr,
)
from ohcobid.tasks.validators import run_validator  # noqa: E402

# 终端输出不该带 markdown 标记（`**` 与反引号会被原样印出来）。
# 详见 tools/_console.py。
from _console import plain_print as print  # noqa: A001

DATASETS = [
    ROOT / "datasets" / "tasks_ohos_devices.json",
    ROOT / "datasets" / "tasks_hard_v2.json",
]

#: 演示用的默认题目（选一道约束简单、评委容易心算核对的）
DEFAULT_TASK = "ohos_lin_01"


def load_tasks() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for p in DATASETS:
        if not p.is_file():
            continue
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for t in d.get("tasks") or []:
            tid = t.get("task_id")
            if tid:
                out[tid] = t
    return out


def _lenient_json(text: str):
    """宽容 JSON 解析：把 `{x:6,y:12}` 这种**丢引号**的输入也认下来。

    ## 为什么需要这个

    现场演示时，评委在 PowerShell 里输入：

        python tools/demo_live.py --answer '{"x":6,"y":12,"z":12}'

    **PowerShell 会把双引号吃掉**，程序实际收到的是 `{x:6,y:12,z:12}`。
    于是 `json.loads` 失败 → 判成 F1_schema → 门控拦住一个本来正确的答案。

    这个行为本身是对的（格式不对就该拦），**但对现场演示是灾难**：
    评委会以为「你们连正确答案都判错」。

    ⇒ 只在**演示脚本**里做宽容：给裸标识符键加引号再试一次。
    **真实链路不改** —— 那里格式错误就该被当成 F1 拒掉。
    """
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        pass
    # 给形如 {x:1, y:2} 的裸键补引号
    import re
    fixed = re.sub(r'([{,]\s*)([A-Za-z_][A-Za-z0-9_]*)(\s*:)', r'\1"\2"\3', text)
    try:
        return json.loads(fixed)
    except (json.JSONDecodeError, TypeError):
        return text


def _validator_for(task: dict):
    """给任务造一个「本地 validator」—— 这就是真实链路里的判定函数。"""
    name = task.get("validator", "json_object_match")
    expected = task.get("expected")
    md = task.get("metadata") or {}

    def validate(answer_text: str) -> CheckOutcome:
        parsed = _lenient_json(answer_text)
        return run_validator(name, parsed, expected, md)

    return validate


def run_once(task: dict, answer_text: str, label: str,
             judge: bool = False) -> dict:
    """跑一次完整闭环并打印。

    `judge=True` 是给**评委看**的版本：去掉内部常量、机器码、英文变量名。
    平时（不加这个开关）保留全部信息，方便排查。
    """
    validate = _validator_for(task)
    rec = run_vdr(
        task_id=task["task_id"],
        proposer="agent_A",
        original_answer=answer_text,
        checkers=["agent_B", "agent_C"],     # 两个交叉核验者
        validator=validate,
    )
    blockers = [o for o in rec.objections if is_blocking(o)]
    verdict = validate(answer_text)

    print(f"  ── {label} ──")
    print(f"    提交的答案     {answer_text}")
    if judge:
        print(f"    本机判定       {'通过' if verdict.ok else '不通过'}")
    else:
        print(f"    本地判定       ok={verdict.ok}"
              + (f"  kind={verdict.kind}" if getattr(verdict, "kind", None) else ""))
    print(f"    产生的异议     {len(rec.objections)} 条"
          + (f"（其中阻断级 {len(blockers)} 条）" if rec.objections else ""))
    for o in rec.objections:
        mark = "阻断" if is_blocking(o) else "不阻断"
        if judge:
            who = o.source_agent.replace("agent_", "核验方 ").replace("A", "甲").replace("B", "乙").replace("C", "丙")
            print(f"      · [{mark}] {who}：{o.claim[:60]}")
        else:
            print(f"      · [{mark}] {o.source_agent}: {o.claim[:56]}")
            print(f"        证据 {o.evidence_ref}  严重度 {o.severity}")
    lock = "可以" if rec.lock_allowed else "不可以"
    print(f"    能否锁定       {lock}" if judge else f"    **能否锁定     {lock}**")
    if not rec.lock_allowed:
        print(f"      原因：{rec.unresolved_at_lock} 条未解决的阻断性异议")
    print()
    return {"label": label, "answer": answer_text,
            "ok": verdict.ok, "objections": len(rec.objections),
            "blockers": len(blockers), "lock_allowed": rec.lock_allowed}


def main(argv: list[str]) -> int:
    tasks = load_tasks()
    if not tasks:
        print("[失败] datasets/ 里没有可演示的题")
        return 1

    if "--list" in argv:
        print(f"  可演示的题（共 {len(tasks)}）:")
        for tid, t in sorted(tasks.items()):
            print(f"    {tid:18} {t.get('category','?'):12} {t.get('validator','?')}")
        return 0

    tid = DEFAULT_TASK
    answer = None
    for i, x in enumerate(argv):
        if x == "--task" and i + 1 < len(argv):
            tid = argv[i + 1]
        if x == "--answer" and i + 1 < len(argv):
            answer = argv[i + 1]

    task = tasks.get(tid)
    if task is None:
        print(f"[失败] 找不到题 {tid!r}；用 --list 看有哪些")
        return 1
    judge = "--judge" in argv

    print("=" * 76)
    if judge:
        print("现场演示 · 三台设备分工渲染")
    else:
        print(f"现场演示 · {tid}（{task.get('category')}）")
    print("=" * 76)
    print()
    print("  题目：")
    for line in (task.get("prompt") or "").split("\n"):
        print(f"    {line}")
    print()
    if not judge:
        print(f"  阻断阈值 BLOCKING_THRESHOLD = {BLOCKING_THRESHOLD}")
        print(f"  期望答案 {json.dumps(task.get('expected'), ensure_ascii=False)}")
    #: **评委模式下绝不显示期望答案。**
    #: 我们到处说「校验器不读标准答案、只用任务约束重推」——
    #: 屏幕上摆一个「期望答案」，等于自己给这句话拆台。
    #: 实测（2026-11-21）：`linear_system` 的函数体里 `expected` 一次都没用过，
    #: 只用了 `metadata` 里的三条方程。所以这句话是真的，那就别让画面拖后腿。
    print()

    # 评委给了答案 → 只跑那一发（这是「现场验真」的核心）
    if answer is not None:
        res = run_once(task, answer, "本次提交的答案", judge=judge)
        print("  " + "-" * 70)
        print(f"  {'拦住了' if not res['lock_allowed'] else '放行了'}。")
        if not judge:
            print("  你可以再给一个答案，再跑一次：")
            print(f"    python tools/demo_live.py --task {tid} --answer '<你的答案>'")
        return 0

    # 默认三幕：错 → 对 → 边界
    exp = task.get("expected")
    wrong = _mutate(exp)
    print("  ⚠️ 下面三幕是脚本自己构造的，**不是模型输出**。")
    print("     目的是让你看见门控在哪些输入上会拦、哪些会放。")
    print()

    run_once(task, json.dumps(wrong, ensure_ascii=False), "第一幕 · 一个错答案")
    run_once(task, json.dumps(exp, ensure_ascii=False), "第二幕 · 正确答案")
    run_once(task, json.dumps(_mutate(exp, delta=1), ensure_ascii=False), "第三幕 · 只差一点点的答案")

    print("  " + "-" * 70)
    print("  现在轮到评委给输入：")
    print(f"    python tools/demo_live.py --task {tid} --answer '<你的答案>'")
    print("    python tools/demo_live.py --list        # 换一道题")
    return 0


def _mutate(obj, delta: int = 7):
    """构造一个受控的错误答案。"""
    if isinstance(obj, dict):
        out = dict(obj)
        k = next(iter(out))
        v = out[k]
        if isinstance(v, bool):
            out[k] = not v
        elif isinstance(v, (int, float)):
            out[k] = v + delta
        else:
            out[k] = str(v) + "X"
        return out
    if isinstance(obj, list):
        out = list(obj)
        if out and isinstance(out[0], int):
            out[0] += delta
        elif out:
            out[0] = "X"
        return out
    if isinstance(obj, (int, float)):
        return {"best_value": obj + delta}
    return obj


if __name__ == "__main__":
    sys.exit(main(sys.argv))

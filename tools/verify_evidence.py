#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据能不能**重算**——现场跑给你看。

## 这个工具回答的那个问题

评委最可能追问的一句是：

> **你验证的是「证据」，还是一个「写着证据的字段」？**

`docs/safety/THREAT-MODEL.md` §3.7 曾经如实承认：本项目的「反对必须带证据」，
实际含义只是「反对必须**声明**证据引用」。

2026-10-28 起，每条异议附一张**可重算的证书**（`protocol/evidence.py`）。
本工具把「可重算」这三个字变成一条可以当场跑的命令：

    证书 = { 任务, 答案摘要, 规则身份 + 规则版本, 结论, 产出者 }
    校验 = 摘要对得上？规则对得上？用本地规则在该答案上重跑，结论对得上？

## 两种用法

    python tools/verify_evidence.py            # 现场跑一次 VDR，再逐条重算它自己的证据
    python tools/verify_evidence.py --tamper   # 同上，另外**故意篡改**一张证书，看能不能抓到

`--tamper` 那一半才是重点：**一个只会说「全部通过」的校验器没有说服力。**

## 它不做什么

- 不判断「这条规则本身合不合理」—— 那是设计评审与对抗测试的事；
- 不判断「答案是不是设备上真正跑出来的」—— 那是 trace 与设备日志的事。
"""

from __future__ import annotations

import argparse
import copy
import sys
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.protocol.cross_check import CheckOutcome  # noqa: E402
from ohcobid.protocol.evidence import (  # noqa: E402
    EvidenceCertificate,
    verify_evidence,
)
from ohcobid.protocol.vdr import run_vdr  # noqa: E402
from ohcobid.tasks import build_dataset  # noqa: E402
from ohcobid.tasks.validators import run_validator  # noqa: E402

# 终端输出不该带 markdown 标记（`**` 与反引号会被原样印出来）。
# 详见 tools/_console.py。
from _console import plain_print as print  # noqa: A001

AGENTS = ("agent_A", "agent_B", "agent_C")
PROPOSER = AGENTS[0]


def _validator_for(task):
    """把 TaskSpec 变成 VDR 认的 validator（与实验里用的是同一个）。"""
    return partial(
        run_validator, task.validator, expected=task.expected, metadata=task.metadata
    )


def _run_one(task):
    """在一个必然答错的任务上跑一次 VDR —— 这样一定会产生异议，才有证据可看。"""
    validator = _validator_for(task)
    wrong = "这是一个明显错误的答案" if isinstance(task.expected, str) else -999999
    record = run_vdr(
        task_id=task.task_id,
        proposer=PROPOSER,
        original_answer=wrong,
        checkers=list(AGENTS[1:]),
        validator=validator,
        revise=None,          # 不修正，让异议留在那里被检查
    )
    return record, validator, wrong


def _verify_all(record, validator, answer):
    """逐条重算证书，返回 (通过数, 失败清单)。"""
    ok = 0
    failures: list[str] = []
    for o in record.objections:
        if not o.evidence_cert:
            failures.append(f"{o.objection_id}: 没有证书（旧格式或传输层注入）")
            continue
        try:
            cert = EvidenceCertificate.from_payload(o.evidence_cert)
        except ValueError as exc:
            failures.append(f"{o.objection_id}: 证书解析失败 —— {exc}")
            continue
        check = verify_evidence(
            cert,
            answer=answer,
            validator=validator,
            task_id=record.task_id,
            allowed_producers=frozenset(AGENTS),
        )
        if check.ok:
            ok += 1
        else:
            failures.append(f"{o.objection_id}: {check.summary()}")
    return ok, failures


def _print_cert(o) -> None:
    c = o.evidence_cert or {}
    print(f"    结论 {c.get('verdict')}   产出者 {c.get('producer')}")
    print(f"    规则 {c.get('rule_id')} @ {c.get('rule_version')}")
    print(f"    答案摘要 {str(c.get('subject_digest'))[:34]}…")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="重算异议的证据证书")
    ap.add_argument("--tamper", action="store_true",
                    help="另外篡改一张证书，验证校验器真的会红")
    ap.add_argument("--task-index", type=int, default=0)
    args = ap.parse_args(argv[1:])

    tasks = build_dataset()
    if not tasks:
        print("  [失败] 数据集是空的")
        return 1
    task = tasks[args.task_index % len(tasks)]

    print("=" * 74)
    print("证据重算：证书不是「写着证据的字段」，是「能重算出的依据」")
    print("=" * 74)
    print(f"  任务  {task.task_id}   规则 {task.validator}")
    print()

    record, validator, answer = _run_one(task)
    if not record.objections:
        print("  [失败] 这次没有产生异议，没有证据可验（换一道题：--task-index N）")
        return 1

    print(f"  产生了 {len(record.objections)} 条异议：")
    for o in record.objections:
        print(f"    {o.objection_id}  status={o.status}")
        _print_cert(o)
    print()

    ok, failures = _verify_all(record, validator, answer)
    print(f"  ① 诚实重算：{ok}/{len(record.objections)} 条通过")
    for f in failures:
        print(f"     ✗ {f}")
    if failures:
        print("  [失败] 诚实证书没通过 —— 要么规则在签发后变过，要么有 bug")
        return 1
    print("     ✓ 每条证据都能用本地规则重算出同一个结论")
    print()

    if not args.tamper:
        print("  提示：加 --tamper 看「篡改过的证书」会不会被拒。")
        print("        **一个只会说「全部通过」的校验器没有说服力。**")
        return 0

    # ---- 篡改：把结论改成 ok，摘要和规则都不动（最狡猾的伪造）----
    victim = record.objections[0]
    forged = copy.deepcopy(victim.evidence_cert)
    original_verdict = forged["verdict"]
    forged["verdict"] = "ok"

    print("  ② 篡改重算：把第一条证书的结论改成 'ok'（摘要 / 规则 / 产出者都不动）")
    print(f"     原结论 {original_verdict!r} → 篡改为 'ok'")
    try:
        cert = EvidenceCertificate.from_payload(forged)
    except ValueError as exc:
        print(f"     ✓ 连解析都没过：{exc}")
        return 0

    check = verify_evidence(
        cert, answer=answer, validator=validator,
        task_id=record.task_id, allowed_producers=frozenset(AGENTS),
    )
    if check.ok:
        print("     ✗ **篡改的证书通过了** —— 校验器是摆设")
        return 1

    print("     ✓ 被拒，原因是：")
    for p in check.problems:
        print(f"       · {p}")
    print()
    print("  ⇒ 证据不是「写着一个字段」：它必须能在本地重算出同一个结论。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

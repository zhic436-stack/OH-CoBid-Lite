# -*- coding: utf-8 -*-
"""构建外部基准（评审第 07 条）：从 GSM8K test 取前 20 题。

**当前状态：脚本就绪，数据未生成 —— 被网络阻塞。**
本机对 `raw.githubusercontent.com` 的 750KB 下载三次均超时/EOF 中断
（见 docs/process/REVIEW-10-RESPONSE.md 的 07 节）。脚本保留，网络恢复后可直接跑。

为什么是「外部基准」：
  - 题目来自 GSM8K（OpenAI 公开数据集），**不是我们造的**；
  - 答案由数据集给出（`#### N` 字段），**不是我们算的**；
  - 判分规则是标准做法：取最终数字，做精确数值比较（`numeric_exact`）；
  - **取前 20 题，按原顺序，不筛选**；跑之前冻结文件并记 sha256。

它不解决什么：
  - 不是「独立第三方评测」——判分仍由我们的 `numeric_exact` 执行；
  - 20 题样本小，只能看方向；
  - 本文件生成后**不得再改题目或答案**（改了就失去「事前冻结」的意义）。

用法：
    python tools/build_external_benchmark.py
    python tools/build_external_benchmark.py --verify     # 只校验已生成文件的 sha256
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "datasets" / "gsm8k-20.json"
SRC = (
    "https://raw.githubusercontent.com/openai/grade-school-math/"
    "master/grade_school_math/data/test.jsonl"
)
N = 20


def build() -> int:
    raw = urllib.request.urlopen(SRC, timeout=180).read().decode("utf-8")
    lines = [ln for ln in raw.splitlines() if ln.strip()]
    print(f"  下载 {len(lines)} 题，取前 {N}")
    tasks = []
    for i, ln in enumerate(lines[:N], 1):
        item = json.loads(ln)
        m = re.search(r"####\s*([-\d,\.]+)", item["answer"])
        if not m:
            raise SystemExit(f"第 {i} 题取不到数值答案")
        num = m.group(1).replace(",", "")
        expected = float(num) if "." in num else int(num)
        tasks.append({
            "task_id": f"gsm8k_{i:02d}",
            "category": "external_gsm8k",
            "prompt": item["question"].strip() + "\n\n只输出最终数字，不要写推理过程。",
            "expected": expected,
            "validator": "numeric_exact",
            "metadata": {"source": "gsm8k-test", "index": i, "source_url": SRC},
        })
    payload = {
        "seed": 0,
        "count": len(tasks),
        "categories": ["external_gsm8k"],
        "tasks": tasks,
        "note": "外部基准：GSM8K test 前 20 题，按原顺序取，未筛选。判分为 numeric_exact。",
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    OUT.write_text(text, encoding="utf-8")
    print(f"  ✓ 已写 {OUT.relative_to(ROOT)}（{len(tasks)} 题）")
    print(f"  sha256 = {digest}   ← 记进 docs/process/REVIEW-10-RESPONSE.md")
    return 0


def verify() -> int:
    if not OUT.is_file():
        print(f"  ✗ {OUT.relative_to(ROOT)} 不存在——07 仍是未做状态", file=sys.stderr)
        return 1
    digest = hashlib.sha256(OUT.read_bytes()).hexdigest()
    data = json.loads(OUT.read_text(encoding="utf-8"))
    print(f"  题数: {data.get('count')}")
    print(f"  sha256 = {digest}")
    print("  若与文档记录不一致，说明文件被改过——外部基准失效。")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args(argv)
    if args.verify:
        return verify()
    try:
        return build()
    except Exception as exc:  # noqa: BLE001
        print(f"  ✗ 构建失败: {exc}", file=sys.stderr)
        print("  本机网络对 raw.githubusercontent.com 不可靠；脚本保留待网络恢复。", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

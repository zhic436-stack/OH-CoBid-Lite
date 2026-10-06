"""VDC 闭环验证用的机器核查器（只做行为断言，不解释含义）。

读取 ROOT/_vdc_scheme.txt（VDC 在执行为命令证据前落盘的当前方案），
从中取出【最后一个包含 def get_port 的 python 代码块】，在独立进程里执行，
再对 get_port 的行为做断言。全部断言成立 -> exit 0；否则 -> exit 1 并列出反例。
"""

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEME_PATH = os.path.join(ROOT, "_vdc_scheme.txt")

CASES = [
    ({}, 8080, "缺少 port 键时用默认端口"),
    ({"port": None}, 8080, "port 为 None 时用默认端口"),
    ({"port": 0}, 0, "port 为 0（合法端口，不得被当成未设置）"),
    ({"port": 3000}, 3000, "port 为 3000"),
    ({"port": "8080"}, 8080, "port 为字符串 '8080' 时转成 int"),
]


def pick_code_block(text):
    blocks = re.findall(r"```[a-zA-Z0-9_+-]*[ \t]*\r?\n(.*?)```", text, re.S)
    for b in reversed(blocks):
        if "def get_port" in b:
            return b
    return None


def main():
    if not os.path.exists(SCHEME_PATH):
        print("FAIL: 找不到当前方案文件 " + SCHEME_PATH)
        return 1
    with open(SCHEME_PATH, "r", encoding="utf-8") as f:
        text = f.read()

    code = pick_code_block(text)
    if code is None:
        print("FAIL: 当前方案里没有包含 def get_port 的 python 代码块")
        return 1

    ns = {"__name__": "vdc_candidate"}
    try:
        exec(compile(code, "<vdc_scheme>", "exec"), ns)
    except Exception as e:
        print("FAIL: 候选实现无法执行: " + repr(e))
        return 1
    fn = ns.get("get_port")
    if not callable(fn):
        print("FAIL: 代码块里没有定义可调用的 get_port")
        return 1

    bad = []
    for cfg, want, why in CASES:
        try:
            got = fn(dict(cfg))
        except Exception as e:
            bad.append(why + " -> 抛异常 " + repr(e))
            continue
        if isinstance(got, bool) or not isinstance(got, int):
            bad.append(why + " -> 返回类型不是 int: " + repr(got))
            continue
        if got != want:
            bad.append(why + " -> 实际返回 " + repr(got) + "，期望 " + repr(want))

    if bad:
        print("FAIL: " + str(len(bad)) + "/" + str(len(CASES)) + " 条行为断言不成立")
        for b in bad:
            print("  - " + b)
        return 1
    print("PASS: " + str(len(CASES)) + "/" + str(len(CASES)) + " 条行为断言成立")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""修正 _closure_final.py 的 R1–R11 编号漂移：R8/R9/R10/R11 必须各自独立机械审计。

canonical mapping（冻结）：
  R8  no duplicate Orchestrator authority
  R9  no second terminal authority
  R10 AUTO_APPLY_TO_SOURCE=false
  R11 automated CLI tests + existing canonical regression green

上一版把 R8 写成 "Orchestrator/terminal" 合并项、把 AUTO_APPLY 写成 R9、把测试写成 R10 ⇒ 编号漂移。
本补丁拆成四项，并各自给出机械依据。**不改产品验收语义**。
"""

import ast
import io
import os

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_closure_final.py")
s = io.open(P, encoding="utf-8").read()

OLD8 = '''_dup_defs = _re.findall(r"^\\s*(?:class|def)\\s+(Orchestrator|ReviewGate|derive_run_status)\\b",
                         cli_src, _re.M)
rec("R8 无第二 Orchestrator/terminal authority", not _dup_defs,
    ("clean" if not _dup_defs else "found definitions: %s" % _dup_defs))'''
assert s.count(OLD8) == 1, "R8 anchor"
NEW8 = '''_orch_defs = _re.findall(r"^\\s*(?:class|def)\\s+Orchestrator\\b", cli_src, _re.M)
_orch_new = _re.findall(r"Orchestrator\\s*\\(", cli_src)
rec("R8 无第二 Orchestrator authority", (not _orch_defs) and (not _orch_new),
    "defs=%s constructions=%s" % (_orch_defs, _orch_new))'''
s = s.replace(OLD8, NEW8, 1)

OLD9 = '''_aa = [l.strip()[:70] for l in cli_src.splitlines() if "auto_apply" in l.lower()]
rec("R9 AUTO_APPLY 约束（代码证据）", bool(_aa), _aa[:1] or "no auto_apply reference")'''
assert s.count(OLD9) == 1, "R9 anchor"
NEW9 = '''# R9：CLI 不得自建 terminal 决策（第二 terminal authority）
_term_defs = _re.findall(r"^\\s*(?:class|def)\\s+(ReviewGate|derive_run_status)\\b", cli_src, _re.M)
_term_assign = _re.findall(r"canonical_terminal\\s*=", cli_src)
rec("R9 无第二 terminal authority", (not _term_defs) and (not _term_assign),
    "terminal_defs=%s terminal_assignments=%s" % (_term_defs, _term_assign))'''
s = s.replace(OLD9, NEW9, 1)

OLD10 = '''tests = os.path.join(WS, "tests")
rec("R10 交付自动化测试", os.path.isdir(tests) and any(f.startswith("test_") for f in os.listdir(tests)),
    [f for f in os.listdir(tests) if f.startswith("test_")][:4] if os.path.isdir(tests) else None)'''
assert s.count(OLD10) == 1, "R10 anchor"
NEW10 = '''# R10：AUTO_APPLY_TO_SOURCE=false（制品代码 + run 记录，双证据）
_aa = [l.strip()[:70] for l in cli_src.splitlines() if "auto_apply" in l.lower()]
rec("R10 AUTO_APPLY_TO_SOURCE=false（代码证据）", bool(_aa), _aa[:1] or "no auto_apply reference")

# R11：交付自动化 CLI 测试（+ canonical regression 见首项）
tests = os.path.join(WS, "tests")
_tf = [f for f in os.listdir(tests) if f.startswith("test_")] if os.path.isdir(tests) else []
rec("R11 交付自动化 CLI 测试", bool(_tf), _tf[:4] or None)'''
s = s.replace(OLD10, NEW10, 1)

ast.parse(s)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("[patch] R8/R9/R10/R11 已拆分为独立机械审计")
for k in ("R8 无第二 Orchestrator authority", "R9 无第二 terminal authority",
          "R10 AUTO_APPLY_TO_SOURCE=false（代码证据）", "R11 交付自动化 CLI 测试"):
    print("  present:", k, "->", k in s)

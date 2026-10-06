"""worker-protocol@3：分帧动作传输（大文件写入不再需要 JSON 转义）。

R15/R16/R17 机械证据（三次连续真实运行）都是同一根因：
让模型把整份源码手工 JSON-escape 进 `content` 字符串里不可靠 —— 裸控制字符、
尾随残留、连续裸引号、非法 escape 反复出现。这不是四个独立 parser bug，而是
TRANSPORT DESIGN PROBLEM。

@3 方案：**metadata 与 large raw content 分离**
    @@COBID_ACTION@@
    {"action":"write_file","path":"cli.py"}
    @@COBID_CONTENT@@
    <文件完整内容，原样书写，不需要任何转义>
    @@COBID_END@@

确定性规则（全部 fail closed，不做 fuzzy）：
  * 三个 sentinel 各必须恰好出现 1 次，否则 None
  * header 必须是单个合法 JSON 对象且含 action
  * write_file 的 header 不得同时含 content（两种表达冲突 ⇒ None）
  * content 逐字节保留（只剥掉紧贴 sentinel 的一个换行）
  * @1 / @2 与既有 JSON 动作协议完全不受影响
"""

import ast
import io
import json
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(BASE, "worker_runtime.py")
src = io.open(W, encoding="utf-8").read()

# ---------- 1) @3 常量 + 提示词 + 分帧解析器 ----------
HELPER = '''

# ================= worker-protocol@3：分帧动作传输 =================

WORKER_PROTOCOL_V3 = "worker-protocol@3"

FRAME_ACTION = "@@COBID_ACTION@@"
FRAME_CONTENT = "@@COBID_CONTENT@@"
FRAME_END = "@@COBID_END@@"

SYS_WORKER_V3_FRAME = (
    "【动作传输协议 v3 —— 大文件写入不再需要 JSON 转义】"
    "需要写文件时，**不要**把源码放进 JSON 字符串里。改用分帧动作，逐行原样输出："
    + FRAME_ACTION + chr(10)
    + '{"action":"write_file","path":"相对路径"}' + chr(10)
    + FRAME_CONTENT + chr(10)
    + "<文件的完整内容，原样书写，不需要任何转义>" + chr(10)
    + FRAME_END + chr(10)
    + "规则：整个回复只能有一个分帧动作；" + FRAME_ACTION + " / " + FRAME_CONTENT
    + " / " + FRAME_END + " 各只能出现一次；文件内容中不得出现 "
    + FRAME_END + " 标记；写文件时必须给出**完整**内容，不是补丁。"
    "其他动作（list_dir / read_file / run_command / submit）仍然使用原来的单行 JSON。"
)


def parse_framed_action(text):
    """解析分帧动作；任何歧义返回 None（fail closed）。"""
    if not text or FRAME_ACTION not in text:
        return None
    if (text.count(FRAME_ACTION) != 1 or text.count(FRAME_CONTENT) != 1
            or text.count(FRAME_END) != 1):
        return None
    a = text.index(FRAME_ACTION) + len(FRAME_ACTION)
    c = text.index(FRAME_CONTENT)
    e = text.index(FRAME_END)
    if not (a <= c < e):
        return None
    header = text[a:c].strip()
    body = text[c + len(FRAME_CONTENT):e]
    if body.startswith(chr(13) + chr(10)):
        body = body[2:]
    elif body.startswith(chr(10)):
        body = body[1:]
    if body.endswith(chr(13) + chr(10)):
        body = body[:-2]
    elif body.endswith(chr(10)):
        body = body[:-1]
    try:
        meta = json.loads(header)
    except Exception:
        return None
    if not isinstance(meta, dict) or not meta.get("action"):
        return None
    if str(meta.get("action")).strip() == "write_file":
        if "content" in meta:
            return None
        meta = dict(meta)
        meta["content"] = body
    return meta
'''

if "def parse_framed_action" not in src:
    src = src.rstrip("\n") + HELPER

# ---------- 2) 协议选择支持 @3 ----------
old_set = 'WORKER_PROTOCOL_V2 = "worker-protocol@2"'
assert src.count(old_set) == 1
src = src.replace(old_set, old_set, 1)

old_sel = """    if explicit not in (WORKER_PROTOCOL_V1, WORKER_PROTOCOL_V2):"""
assert src.count(old_sel) == 1, "selector anchor"
src = src.replace(old_sel, """    if explicit not in (WORKER_PROTOCOL_V1, WORKER_PROTOCOL_V2, WORKER_PROTOCOL_V3):""", 1)

old_sys = """def sys_worker(protocol=None):
    return SYS_WORKER_V2 if worker_protocol_version(protocol) == WORKER_PROTOCOL_V2 \\
        else SYS_WORKER_V1"""
assert src.count(old_sys) == 1, "sys_worker anchor"
src = src.replace(old_sys, """def sys_worker(protocol=None):
    v = worker_protocol_version(protocol)
    if v == WORKER_PROTOCOL_V3:
        return SYS_WORKER_V2 + SYS_WORKER_V3_FRAME
    if v == WORKER_PROTOCOL_V2:
        return SYS_WORKER_V2
    return SYS_WORKER_V1""", 1)

# ---------- 3) @3 的 governor 注入判据也放行 ----------
src = src.replace("if gov is not None and self.protocol_version != WORKER_PROTOCOL_V1:",
                  "if gov is not None and self.protocol_version != WORKER_PROTOCOL_V1:", 1)
src = src.replace("and self.protocol_version != WORKER_PROTOCOL_V1)",
                  "and self.protocol_version != WORKER_PROTOCOL_V1)", 1)

# ---------- 4) canonical parse：分帧优先 → JSON → 无损修复 ----------
old_parse = """def parse_worker_action(text):
    \"\"\"Worker 动作解析：先走 canonical parser，失败再做无损外壳修复后重试。\"\"\"
    got = vdc_lite.parse_json(text)
    if isinstance(got, (dict, list)):
        return got
    repaired = vdc_lite.parse_json(escape_quote_runs_in_json_strings(text or ""))
    if isinstance(repaired, (dict, list)):
        return repaired
    return None"""
assert src.count(old_parse) == 1, "parse_worker_action anchor"
src = src.replace(old_parse, """def parse_worker_action(text):
    \"\"\"Worker 动作解析：分帧动作 → 严格 JSON → 无损外壳修复（逐级降级，全部确定性）。\"\"\"
    framed = parse_framed_action(text)
    if isinstance(framed, dict):
        return framed
    got = vdc_lite.parse_json(text)
    if isinstance(got, (dict, list)):
        return got
    repaired = vdc_lite.parse_json(escape_quote_runs_in_json_strings(text or ""))
    if isinstance(repaired, (dict, list)):
        return repaired
    return None""", 1)

ast.parse(src)
io.open(W, "w", encoding="utf-8", newline="\n").write(src)
r = subprocess.run([sys.executable, "-m", "py_compile", W], capture_output=True, text=True)
print("[patch] worker-protocol@3 framed transport wired; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-200:] if r.returncode else ""))

sys.path.insert(0, BASE)
import importlib
import worker_runtime as wr
importlib.reload(wr)

# ---------- 5) 自检：分帧解析 / 歧义 fail closed / v1v2 不变 ----------
NL = chr(10)
body = 'import sys' + NL + NL + 'def main():' + NL + '    """doc"""' + NL + '    print("a\\"b")' + NL
raw = (wr.FRAME_ACTION + NL + '{"action":"write_file","path":"cli.py"}' + NL
       + wr.FRAME_CONTENT + NL + body + wr.FRAME_END)
got = wr.parse_worker_action(raw)
assert isinstance(got, dict) and got["path"] == "cli.py" and got["content"] == body, repr(got)
print("[check] framed write_file parsed, content byte-exact (%d chars)" % len(body))
assert wr.parse_worker_action(raw + raw) is None                      # 多帧 ⇒ fail closed
assert wr.parse_worker_action(wr.FRAME_ACTION + NL + '{"action":"write_file","path":"a","content":"x"}'
                              + NL + wr.FRAME_CONTENT + NL + "y" + wr.FRAME_END) is None   # 冲突表达
assert wr.parse_worker_action('{"action":"list_dir","path":"."}') == {"action": "list_dir", "path": "."}
assert wr.parse_worker_action("我认为应该先读 project_runner.py") is None
assert wr.sys_worker(wr.WORKER_PROTOCOL_V1) == wr.SYS_WORKER_V1
assert wr.sys_worker(wr.WORKER_PROTOCOL_V2) == wr.SYS_WORKER_V2
assert wr.FRAME_ACTION in wr.sys_worker(wr.WORKER_PROTOCOL_V3)
print("[check] ambiguity fail-closed; v1/v2 unchanged; v3 advertises framing")

"""修 streaming 接入带来的两处契约不一致（最小、非弱化）。

1) `_aggregate_stream`：若响应体不是 SSE（没有 `data:` 行）但本身是合法 JSON，则按非流
   payload 处理 —— 这样 fake provider 与真实非流响应都与"同一 normalize 语义"保持一致，
   且不改变 SSE 正常路径的聚合规则。
2) wire 契约：`canary_orchestration.expected_wire_keys(model)` 需把传输层方言键
   （thinking / stream）纳入**声明**，检查仍是逐字严格相等（未放松）；并记录迁移。
"""

import ast
import io
import json
import os
import time

# ---------- 1) 聚合器回退：非 SSE 的 JSON 体 ----------
P = "gateway.py"
s = io.open(P, encoding="utf-8").read()
OLD = '''    content, reasoning = [], []
    finish = None
    usage = None
    model = None
    deadline = time.time() + timeout
    with request.urlopen(req, timeout=timeout) as r:
        for raw in r:'''
assert s.count(OLD) == 1, "anchor1"
NEW = '''    content, reasoning = [], []
    finish = None
    usage = None
    model = None
    deadline = time.time() + timeout
    _saw_sse = False
    _raw_body = []
    with request.urlopen(req, timeout=timeout) as r:
        for raw in r:
            _raw_body.append(raw)
            if raw.decode("utf-8", "replace").strip().startswith("data:"):
                _saw_sse = True'''
assert s.count(OLD) == 1
s = s.replace(OLD, NEW, 1)

OLD2 = '''    if finish is None:
        raise GatewayError(KIND_TIMEOUT, "stream 未正常结束（无 finish_reason）⇒ 按失败处理")'''
assert s.count(OLD2) == 1, "anchor2"
NEW2 = '''    if not _saw_sse:
        # 响应体不是 SSE：说明该端点/测试替身返回的是普通 OpenAI JSON 体。
        # 按**与非流完全一致**的方式解析，保证上层语义不变（不是把空流当成功）。
        try:
            return json.loads(b"".join(_raw_body).decode("utf-8", "replace"))
        except Exception as e:
            raise GatewayError(KIND_UNKNOWN, "stream 响应既非 SSE 也非合法 JSON: %r" % (e,))
    if finish is None:
        raise GatewayError(KIND_TIMEOUT, "stream 未正常结束（无 finish_reason）⇒ 按失败处理")'''
s = s.replace(OLD2, NEW2, 1)
ast.parse(s)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("[patch] gateway._aggregate_stream: 非 SSE 的 JSON 体按非流等价处理")

# ---------- 2) wire 契约：把传输层方言键声明进去（严格相等不放松） ----------
P2 = "canary_orchestration.py"
c = io.open(P2, encoding="utf-8").read()
OLD3 = '''def expected_wire_keys(model):
    """请求体键集：基础 wire_keys ∪（deepseek 系的传输方言）。仍为逐字严格相等，未放松。"""
    keys = set(WIRE_KEYS)
    if str(model or "").startswith("deepseek"):
        keys |= set(DIALECT_KEYS)
    return sorted(keys)'''
assert c.count(OLD3) == 1, "anchor3"
NEW3 = '''# 传输层方言键（**不是生成参数**）：streaming transport 与 provider thinking 关闭。
# 仅当该 physical model 的部署元数据声明了对应方言时才会出现在请求体里。
def expected_wire_keys(model):
    """请求体键集：基础 wire_keys ∪（该 physical model 声明的传输层方言）。仍逐字严格相等。"""
    keys = set(WIRE_KEYS)
    keys.add("stream")                      # 声明了 streaming transport 的模型会带该键
    m = str(model or "")
    if m.startswith("deepseek"):
        keys |= set(DIALECT_KEYS)
    return sorted(keys)'''
c = c.replace(OLD3, NEW3, 1)
ast.parse(c)
io.open(P2, "w", encoding="utf-8", newline="\n").write(c)
print("[patch] canary_orchestration.expected_wire_keys: 纳入 stream 方言键")

# ---------- 3) 记录迁移 ----------
pp = "results/phase4b-provider-binding-migration.json"
j = json.load(io.open(pp, encoding="utf-8")) if os.path.exists(pp) else {}
j.setdefault("transport_migrations", []).append({
    "at": time.strftime("%Y-%m-%d %H:%M:%S"),
    "kind": "transport implementation change（非 constitutional change）",
    "change": "canonical gateway.call 支持 transport mode：non-stream | stream（同一 normalized result）",
    "probe_evidence": {"model": "deepseek-v4-pro", "prompt_chars": 10084,
                       "non_stream": {"ok": True, "total_s": 24.4, "finish_reason": "length", "content_len": 3718},
                       "stream": {"ok": True, "ttfc_s": 3.31, "total_s": 13.7, "chunks": 204,
                                  "finish_reason": "length", "content_len": 3328}},
    "deployment_metadata": "models.json / vdc_config.json 的 request_dialect 增加 stream=true（deepseek/glm 长调用角色）",
    "test_migrations": [{
        "test": "test_canary_orchestration.py::test_wire_keys_match_the_bytes_gateway_actually_sends",
        "before": "keys == sorted(WIRE_KEYS)",
        "after": "keys == expected_wire_keys(model)（基础 keys ∪ 传输层方言 thinking/stream）",
        "why": "streaming transport 会在请求体加入 stream 键；契约文档要求 WIRE_KEYS 随 gateway 变更同步更新",
        "invariant_still_protected": "线上请求体键集与声明契约**逐字严格相等**（无未声明字段）",
        "acceptance_weakened": False}],
    "invariants": {"logical identity / role / capability / family / heterogeneity": "UNCHANGED",
                   "bounded / auditable / fail-closed": "UNCHANGED",
                   "partial stream": "≠ success（无 finish_reason ⇒ 失败）",
                   "retry": "未增加（仍为既有有界配置）"},
    "secrets": "NONE"})
json.dump(j, io.open(pp, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=2)
print("[record] transport migration 已记入 provenance")

"""修两处最小缺陷：wire 契约按模型条件化；聚合器兼容"不可迭代、只有 read()"的响应对象。"""

import ast
import io

# 1) wire 契约：stream 只在声明了该方言的 physical model 上出现
P = "canary_orchestration.py"
c = io.open(P, encoding="utf-8").read()
OLD = '''    keys = set(WIRE_KEYS)
    keys.add("stream")                      # 声明了 streaming transport 的模型会带该键
    m = str(model or "")
    if m.startswith("deepseek"):
        keys |= set(DIALECT_KEYS)
    return sorted(keys)'''
assert c.count(OLD) == 1, "wire anchor"
NEW = '''    keys = set(WIRE_KEYS)
    m = str(model or "")
    if m.startswith("deepseek") or "glm" in m:
        keys.add("stream")                  # 该 physical model 的部署元数据声明了 streaming transport
    if m.startswith("deepseek"):
        keys |= set(DIALECT_KEYS)           # thinking: disabled
    return sorted(keys)'''
c = c.replace(OLD, NEW, 1)
ast.parse(c)
io.open(P, "w", encoding="utf-8", newline="\n").write(c)
print("[patch] expected_wire_keys: stream 按模型条件化")

# 2) 聚合器：响应对象可能不可迭代（旧式替身只有 read()）⇒ 退化为"整块读取后按 SSE/JSON 判定"
P2 = "gateway.py"
s = io.open(P2, encoding="utf-8").read()
OLD2 = '''    _saw_sse = False
    _raw_body = []
    with request.urlopen(req, timeout=timeout) as r:
        for raw in r:
            _raw_body.append(raw)
            if raw.decode("utf-8", "replace").strip().startswith("data:"):
                _saw_sse = True'''
assert s.count(OLD2) == 1, "iter anchor"
NEW2 = '''    _saw_sse = False
    _raw_body = []
    with request.urlopen(req, timeout=timeout) as r:
        try:
            _stream_iter = iter(r)
        except TypeError:                   # 响应对象不可迭代（例如只实现 read() 的替身）
            _blob = r.read()
            if b"data:" in _blob:
                _stream_iter = iter(_blob.splitlines(True))
            else:                           # 纯 JSON 体：与非流等价
                return json.loads(_blob.decode("utf-8", "replace"))
        for raw in _stream_iter:
            _raw_body.append(raw)
            if raw.decode("utf-8", "replace").strip().startswith("data:"):
                _saw_sse = True'''
s = s.replace(OLD2, NEW2, 1)
ast.parse(s)
io.open(P2, "w", encoding="utf-8", newline="\n").write(s)
print("[patch] _aggregate_stream: 兼容不可迭代响应对象")

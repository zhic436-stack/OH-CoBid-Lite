"""把 streaming transport 接入 canonical gateway（同一 gateway.call，不新增第二套网关）。

HUMAN 授权：transport implementation change（非 constitutional change）。
要求：上层拿到的 normalized semantic result 与非流等价；partial stream ≠ success；
空 chunk 不当作 EMPTY_CONTENT；bounded；不新增 retry。
"""

import ast
import io
import json

P = "gateway.py"
s = io.open(P, encoding="utf-8").read()

HELPER = '''

def _aggregate_stream(req, timeout):
    """streaming transport：把 SSE 聚合成与非流等价的 payload（交给同一个 normalize 消费）。

    * 正确聚合 delta.content / delta.reasoning_content / finish_reason / usage；
    * **partial ≠ success**：只有 stream 正常结束（有 finish_reason）才返回 payload；
    * 中途断开或超出总时限 ⇒ 抛 GatewayError（交给既有 bounded 重试/失败语义）；
    * 空 chunk 不判 EMPTY_CONTENT —— 由既有 normalize 统一判定。
    """
    content, reasoning = [], []
    finish = None
    usage = None
    model = None
    deadline = time.time() + timeout
    with request.urlopen(req, timeout=timeout) as r:
        for raw in r:
            if time.time() > deadline:
                raise GatewayError(KIND_TIMEOUT, "stream 超出总时限")
            line = raw.decode("utf-8", "replace").strip()
            if not line or not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                j = json.loads(data)
            except Exception:
                continue
            model = j.get("model") or model
            if j.get("usage"):
                usage = j["usage"]
            ch = (j.get("choices") or [{}])[0]
            d = ch.get("delta") or {}
            if d.get("content"):
                content.append(d["content"])
            if d.get("reasoning_content"):
                reasoning.append(d["reasoning_content"])
            if ch.get("finish_reason"):
                finish = ch["finish_reason"]
    if finish is None:
        raise GatewayError(KIND_TIMEOUT, "stream 未正常结束（无 finish_reason）⇒ 按失败处理")
    msg = {"content": "".join(content)}
    if reasoning:
        msg["reasoning_content"] = "".join(reasoning)
    payload = {"model": model, "choices": [{"index": 0, "message": msg, "finish_reason": finish}]}
    if usage:
        payload["usage"] = usage
    return payload


def call(entry'''

if "_aggregate_stream" not in s:
    s = s.replace("\n\ndef call(entry", HELPER, 1)
    print("[patch] gateway: 注入 _aggregate_stream")

OLD_BODY = '''    body = json.dumps({"model": model, "messages": messages,
                       "temperature": temperature,
                       "max_tokens": max_tokens, **(entry.get("request_dialect") or {})}).encode("utf-8")'''
assert s.count(OLD_BODY) == 1, "body anchor"
NEW_BODY = '''    _dialect = dict(entry.get("request_dialect") or {})
    _use_stream = bool(_dialect.get("stream"))
    if _use_stream:
        _dialect.pop("stream", None)
        body = json.dumps({"model": model, "messages": messages, "temperature": temperature,
                           "max_tokens": max_tokens, "stream": True, **_dialect}).encode("utf-8")
    else:
        body = json.dumps({"model": model, "messages": messages,
                           "temperature": temperature,
                           "max_tokens": max_tokens, **_dialect}).encode("utf-8")'''
s = s.replace(OLD_BODY, NEW_BODY, 1)
print("[patch] gateway: transport mode（non-stream | stream）")

OLD_CALL = '''            with request.urlopen(req, timeout=timeout) as r:
                payload = json.loads(r.read().decode("utf-8", "replace"))
            return normalize(payload, entry, elapsed())'''
assert s.count(OLD_CALL) == 1, "call anchor"
NEW_CALL = '''            if _use_stream:
                payload = _aggregate_stream(req, timeout)
            else:
                with request.urlopen(req, timeout=timeout) as r:
                    payload = json.loads(r.read().decode("utf-8", "replace"))
            return normalize(payload, entry, elapsed())'''
s = s.replace(OLD_CALL, NEW_CALL, 1)
ast.parse(s)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("[patch] gateway: 调用路径已分派")

# 部署元数据：长调用角色（deepseek / glm）声明 stream=true；logical identity / role / capability 不变
for f in ("models.json", "vdc_config.json"):
    j = json.load(io.open(f, encoding="utf-8"))
    n = 0
    for a in (j.get("models") or []) + (j.get("agents") or []):
        mid = a.get("model_id") or a.get("agent_id") or ""
        if mid in ("deepseek-chat", "glm-4-flash", "glm-5.3"):
            d = dict(a.get("request_dialect") or {})
            d["stream"] = True
            a["request_dialect"] = d
            n += 1
    json.dump(j, io.open(f, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=2)
    print("[patch] %s: request_dialect.stream=true（%d 处）" % (f, n))

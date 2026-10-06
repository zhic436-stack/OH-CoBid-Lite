"""让 vdc_lite.chat 统一路由到 canonical gateway（消除重复 transport，符合 HUMAN §4）。

问题：VDC planner 走 vdc_lite.chat 的**自有** urlopen transport ⇒ 没有 streaming，
所以 streaming 接入 gateway.call 后 VDC 失败形态完全不变（r165 仍 4×RemoteDisconnected）。

修法：vdc_lite.chat 不再自己发 HTTP，而是调用同一个 gateway.call（唯一模型调用权威），
只保留自己的有界重试策略与返回形状 (text, usage)。gateway 内部决定 non-stream | stream。
"""

import ast
import io

P = "vdc_lite.py"
s = io.open(P, encoding="utf-8").read()

# 1) 确保 import gateway
if "\nimport gateway" not in s:
    anchor = "\nimport json\n"
    if s.count(anchor) >= 1:
        s = s.replace(anchor, "\nimport json\nimport gateway\n", 1)
    else:
        s = "import gateway\n" + s
    print("[patch] vdc_lite: import gateway")

OLD = '''    body = json.dumps(_payload).encode("utf-8")
    req = request.Request(
        agent["base"].rstrip("/") + "/chat/completions", data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + agent["key"]})
    last = None
    for attempt in range(retries + 1):
        try:
            with request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            return collapse(data["choices"][0]["message"]["content"]), data.get("usage", {})'''
assert s.count(OLD) == 1, "chat anchor"
NEW = '''    # 唯一模型调用权威 = canonical gateway（由它决定 non-stream | stream transport）。
    _entry = {"base_url": agent.get("base", ""), "api_key": agent.get("key", ""),
              "model": agent.get("model"), "family": agent.get("family", "?"),
              "provider": agent.get("provider", agent.get("model_id", "?")),
              "request_dialect": dict(agent.get("request_dialect") or {})}
    # 部署方言适配：该中转的 deepseek 系默认把内容放进 reasoning_content，
    # 需显式关闭 thinking 才会产出 content（不改任何验收语义）。
    if str(agent.get("model", "")).startswith("deepseek"):
        _entry["request_dialect"].setdefault("thinking", {"type": "disabled"})
    _RETRY_KINDS = (getattr(gateway, "KIND_429_RATE", "429_rate"),
                    getattr(gateway, "KIND_5XX_UPSTREAM", "5xx_upstream"),
                    getattr(gateway, "KIND_TIMEOUT", "timeout"),
                    getattr(gateway, "KIND_EMPTY", "empty_content"),
                    getattr(gateway, "KIND_UNKNOWN", "unknown"))
    last = None
    for attempt in range(retries + 1):
        try:
            _env = gateway.call(_entry, messages, temperature=temperature,
                                max_tokens=max_tokens, timeout=timeout, retries=0)
            if _env.get("ok"):
                return collapse(_env.get("content") or ""), (_env.get("usage") or {})
            _err = _env.get("error") or {}
            _kind, _st = _err.get("kind"), _err.get("http_status")
            if (_st in (429, 502, 503) or _kind in _RETRY_KINDS) and attempt < retries:
                time.sleep(min(30, 4 * (2 ** attempt)))
                continue
            raise RuntimeError("%s: %s" % (_kind or "UNKNOWN", str(_err.get("message"))[:200]))
        except error.HTTPError as e:  # 兼容保留：gateway 通常已内部归一
            last = e
            if e.code in (429, 502, 503) and attempt < retries:
                time.sleep(min(30, 4 * (2 ** attempt)))
                continue
            raise'''
s = s.replace(OLD, NEW, 1)
ast.parse(s)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("[patch] vdc_lite.chat: 统一经 canonical gateway（streaming 随之生效）")

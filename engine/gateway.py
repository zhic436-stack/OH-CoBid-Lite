"""Model Gateway：上层只认一个调用契约，永不关心某家的返回体长什么样。

错误分类直接来自 2026-09-19 的实测教训：
  - 灵域 /models 列出 gpt-5.6、gpt-5.4，但 chat/completions 返回 HTTP 404  -> HTTP_404_MODEL
  - 智谱 glm-5.3 / glm-4.6 返回 200 但响应体没有 choices                     -> BAD_SHAPE
  - 更早实测灵域先 502 后连续 429                                            -> HTTP_5XX_UPSTREAM / HTTP_429_RATE

设计要点：call() 永远返回 envelope，不抛异常，让上层能降级；
         BAD_SHAPE 必须把原始响应体带出来，否则无法定性。
"""

import json
import os
import socket
import time
from urllib import error, request
from urllib.parse import urlsplit

KIND_404_MODEL = "HTTP_404_MODEL"
KIND_429_RATE = "HTTP_429_RATE"
KIND_5XX_UPSTREAM = "HTTP_5XX_UPSTREAM"
KIND_AUTH = "HTTP_AUTH"
KIND_BAD_SHAPE = "BAD_SHAPE"
KIND_TIMEOUT = "TIMEOUT"
KIND_EMPTY = "EMPTY_CONTENT"
KIND_UNKNOWN = "UNKNOWN"

RETRYABLE = (KIND_429_RATE, KIND_5XX_UPSTREAM, KIND_TIMEOUT, KIND_EMPTY)


class GatewayError(Exception):
    def __init__(self, kind, message, http_status=None, raw=""):
        super().__init__(message)
        self.kind = kind
        self.http_status = http_status
        self.raw = raw or ""

    def retryable(self):
        return self.kind in RETRYABLE


KIND_QUOTA = "QUOTA_EXHAUSTED"

# 归一化一致性问题（**不是调用失败**）：例如两种 cache 来源同时存在却互相矛盾。
# 它不该让这次 completion 失败，但必须被看见 —— 否则就是"静默选一个"。
CACHE_INCONSISTENT = "CACHE_USAGE_INCONSISTENT"

# 分类顺序（永久保留，顺序本身是设计的一部分）：
#   provider 语义错误  ->  认证/配额/模型永久错误  ->  HTTP 状态码  ->  响应形状  ->  unknown
# 理由：HTTP 码不能优先于 provider body 的语义错误。
# 否则 503 + model_not_found 会被当成可重试的 5XX，多 Agent 并发时会制造重试风暴。
SEMANTIC_PERMANENT = ("model_not_found", "no available channel", "model not exist",
                      "model_not_exist", "does not exist", "unsupported model")
SEMANTIC_AUTH = ("invalid_api_key", "unauthorized", "authentication_error",
                 "invalid token", "permission denied", "invalid apikey")
SEMANTIC_QUOTA = ("insufficient_quota", "quota", "insufficient balance", "arrears",
                  "billing", "exceeded your current")
SEMANTIC_RATE = ("rate limit", "rate_limit", "too many requests", "requests per")


def classify(status, raw=""):
    """按固定顺序分类：语义错误优先于 HTTP 码。"""
    low = (raw or "").lower()
    for m in SEMANTIC_PERMANENT:
        if m in low:
            return KIND_404_MODEL
    for m in SEMANTIC_AUTH:
        if m in low:
            return KIND_AUTH
    for m in SEMANTIC_QUOTA:
        if m in low:
            return KIND_QUOTA
    for m in SEMANTIC_RATE:
        if m in low:
            return KIND_429_RATE
    return classify_http(status)


def classify_http(status):
    """只看 HTTP 码。语义层由 classify() 负责，本函数不碰响应体。"""
    if status == 404:
        return KIND_404_MODEL
    if status == 429:
        return KIND_429_RATE
    if status in (401, 403):
        return KIND_AUTH
    if status in (500, 502, 503, 504):
        return KIND_5XX_UPSTREAM
    return KIND_UNKNOWN


def _as_int(v):
    """把"能当整数用"的值取成 int；取不到返回 None。**不把缺失当 0。**"""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, str):
        s = v.strip()
        if s.lstrip("-").isdigit():
            return int(s)
    return None


def _details_cached(u):
    """从 prompt_tokens_details 取 cached_tokens。dict 与 list 两种形状都认。

    返回 (value_or_None, present_bool)。`present` 表示**键确实存在**——
    它与"取到了值"是两件事：`{"cached_tokens": null}` 是存在但无值。
    """
    details = u.get("prompt_tokens_details")
    if isinstance(details, dict):
        if "cached_tokens" in details:
            return _as_int(details.get("cached_tokens")), True
        return None, False
    if isinstance(details, list) and details and isinstance(details[0], dict):
        if "cached_tokens" in details[0]:
            return _as_int(details[0].get("cached_tokens")), True
    return None, False


def cache_usage(u):
    """按 precedence 取 provider cache 读数，并保留 provenance 与一致性。

    规则（用户 2026-09-27 裁定；measurement integrity，不是新指标）：

      1. `prompt_tokens_details.cached_tokens` **明确存在** ⇒ 用它；
      2. 否则 `prompt_cache_hit_tokens` **明确存在** ⇒ 用它（DeepSeek 根字段）；
      3. 两者都不存在 ⇒ `None`（unknown）。**绝不默认 0** —— explicit 0 保持 0；
      4. 两种来源同时存在且数值冲突 ⇒ **不静默选一个**：cached 记 None，
         一致性判 INCONSISTENT（`CACHE_INCONSISTENT`）；
      5. `prompt_cache_miss_tokens` 存在 ⇒ 只做一致性检查
         `prompt_tokens == hit + miss`；**不扩展新的 cache analytics**。

    返回 (cached_or_None, detail)。
    """
    d_val, d_present = _details_cached(u)
    hit_present = "prompt_cache_hit_tokens" in u
    hit_val = _as_int(u.get("prompt_cache_hit_tokens"))
    miss_present = "prompt_cache_miss_tokens" in u
    miss_val = _as_int(u.get("prompt_cache_miss_tokens"))
    prompt_tokens = _as_int(u.get("prompt_tokens"))

    d_usable = d_present and d_val is not None
    h_usable = hit_present and hit_val is not None

    conflict = None
    if d_usable and h_usable and d_val != hit_val:
        conflict = {"prompt_tokens_details.cached_tokens": d_val,
                    "prompt_cache_hit_tokens": hit_val}

    if conflict:
        cached, source = None, None
    elif d_usable:
        cached, source = d_val, "prompt_tokens_details.cached_tokens"
    elif h_usable:
        cached, source = hit_val, "prompt_cache_hit_tokens"
    else:
        cached, source = None, None

    null_present = [n for n, p, v in (("prompt_tokens_details.cached_tokens", d_present, d_val),
                                      ("prompt_cache_hit_tokens", hit_present, hit_val))
                    if p and v is None]

    checks = {}
    if h_usable and (miss_present and miss_val is not None) and prompt_tokens is not None:
        checks["prompt_tokens_eq_hit_plus_miss"] = (prompt_tokens == hit_val + miss_val)
    if conflict:
        verdict = "INCONSISTENT"
    elif cached is None and null_present:
        # ★ 与「从未出现该字段」必须分开：字段出现过但没带值，
        #   说明 provider 提到了 cache 却没给可用的读数 —— 这是 PARTIAL，不是 UNKNOWN。
        verdict = "PARTIAL"
    elif cached is None:
        verdict = "UNKNOWN"
    elif miss_present and miss_val is None:
        verdict = "PARTIAL"
    else:
        verdict = "OK"

    detail = {
        "cached_tokens": cached,
        "source": source,
        "present": {
            "prompt_tokens_details.cached_tokens": d_present,
            "prompt_cache_hit_tokens": hit_present,
            "prompt_cache_miss_tokens": miss_present,
        },
        "values": {"prompt_tokens_details.cached_tokens": d_val,
                   "prompt_cache_hit_tokens": hit_val,
                   "prompt_cache_miss_tokens": miss_val},
        "prompt_tokens": prompt_tokens,
        "consistency": {"verdict": verdict, "checks": checks,
                        "problem_kind": CACHE_INCONSISTENT if conflict else None,
                        "conflict": conflict,
                        "present_but_null": sorted(null_present)},
        "rule": "explicit 0 保持 0；缺失一律 None/unknown；冲突不静默择一。",
    }
    return cached, detail


def normalize(payload, entry, latency_ms):
    """把任意 OpenAI 兼容返回体归一化成统一 envelope；形状不对就抛 BAD_SHAPE。"""
    provider = entry.get("provider", entry.get("agent_id", "?"))
    model = entry.get("model", "?")
    family = entry.get("family", "?")
    if not isinstance(payload, dict):
        raise GatewayError(KIND_BAD_SHAPE, "响应不是对象", raw=repr(payload)[:600])
    if "choices" not in payload:
        err = payload.get("error")
        msg = "响应体不含 choices"
        if err is not None:
            msg += "；error=" + json.dumps(err, ensure_ascii=False)[:300]
        raise GatewayError(KIND_BAD_SHAPE, msg,
                           raw=json.dumps(payload, ensure_ascii=False)[:600])
    choices = payload.get("choices") or []
    if not choices:
        raise GatewayError(KIND_EMPTY, "choices 为空数组",
                           raw=json.dumps(payload, ensure_ascii=False)[:400])
    msg = (choices[0] or {}).get("message") or {}
    content = msg.get("content") or ""
    if not content and not msg.get("tool_calls"):
        # 诊断（永久替代早期的一次性 debug dump）：空 content 必须自带可判读的成因证据，
        # 否则无法区分「reasoning 吃光预算（finish_reason=length）」与「上游真的返回空」。
        _fin = (choices[0] or {}).get("finish_reason")
        _rg = msg.get("reasoning_content") or ""
        _u = payload.get("usage") or {}
        raise GatewayError(KIND_EMPTY,
                           "message.content 为空且无 tool_calls"
                           "（finish_reason=%s，reasoning_len=%d，completion_tokens=%s）"
                           % (_fin, len(_rg), _u.get("completion_tokens")),
                           raw=json.dumps(payload, ensure_ascii=False)[:400])
    u = payload.get("usage") or {}
    cached, cache_detail = cache_usage(u)
    return {
        "ok": True,
        "provider": provider,
        "model": model,
        "family": family,
        "content": content,
        "tool_calls": msg.get("tool_calls") or [],
        "usage": {
            "input": int(u.get("prompt_tokens", 0) or 0),
            "output": int(u.get("completion_tokens", 0) or 0),
            # ★ 只在这一处回答问题"provider 到底报了多少 cache 命中"：
            #   明确 0 就是 0；两种来源都没有就是 None（unknown），**不是 0**。
            "cached": cached,
        },
        "usage_detail": cache_detail,
        "latency_ms": latency_ms,
    }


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
    _saw_sse = False
    _done = False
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
                _saw_sse = True
            if time.time() > deadline:
                raise GatewayError(KIND_TIMEOUT, "stream 超出总时限")
            line = raw.decode("utf-8", "replace").strip()
            if not line or not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                _done = True          # SSE 协议的标准正常终止标记（中途断连不会出现）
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
    if not _saw_sse:
        # 响应体不是 SSE：说明该端点/测试替身返回的是普通 OpenAI JSON 体。
        # 按**与非流完全一致**的方式解析，保证上层语义不变（不是把空流当成功）。
        try:
            return json.loads(b"".join(_raw_body).decode("utf-8", "replace"))
        except Exception as e:
            raise GatewayError(KIND_UNKNOWN, "stream 响应既非 SSE 也非合法 JSON: %r" % (e,))
    if finish is None and not _done:
        # 既无 finish_reason 也无 [DONE] ⇒ 流是被中途打断的 partial output，绝不当作成功。
        raise GatewayError(KIND_TIMEOUT, "stream 未正常结束（无 finish_reason 且无 [DONE]）⇒ 按失败处理")
    msg = {"content": "".join(content)}
    if reasoning:
        msg["reasoning_content"] = "".join(reasoning)
    payload = {"model": model, "choices": [{"index": 0, "message": msg, "finish_reason": finish}]}
    if usage:
        payload["usage"] = usage
    return payload


# ---- 部署级 transport：provider 边界必须直连，不得继承本机 env 代理 ----------------
# 实测（2026-10-04，同一 critic 请求、同一 model/dialect/body）：
#   * 经本机 env 代理（HTTP(S)_PROXY=127.0.0.1:7899）：60.96s 抛 IncompleteRead(203 bytes read) ⇒ 长流被截断
#   * 直连同一 host：168.3s / 194.4s 正常结束（finish_reason=stop，content 完整 JSON）
# 因此 provider host 必须豁免出 env 代理。只改 no_proxy（**不是** wire key，不动请求体字节），
# 不改重试次数、不改模型、不改超时；`gateway.request.urlopen` 这一 provider 边界 seam 原样保留。
def _exempt_provider_host_from_proxy(base_url):
    """把 base_url 的 host 加入 no_proxy/NO_PROXY，返回该 host（无法解析时 None）。幂等、只追加、不覆盖既有条目。"""
    host = urlsplit(str(base_url or "")).hostname
    if not host:
        return None
    for name in ("no_proxy", "NO_PROXY"):
        parts = [p.strip() for p in str(os.environ.get(name, "")).split(",") if p.strip()]
        if host not in parts:
            parts.append(host)
            os.environ[name] = ",".join(parts)
    return host


def call(entry, messages, temperature=0.3, max_tokens=4000, timeout=300, retries=1):
    """调用一次。永远返回 envelope；失败时 ok=False 且带 error.kind。"""
    base = entry.get("base_url", "")
    key = entry.get("api_key", "")
    provider = entry.get("provider", entry.get("agent_id", "?"))
    model = entry.get("model", "?")
    family = entry.get("family", "?")
    t0 = time.time()

    def elapsed():
        return int((time.time() - t0) * 1000)

    def fail(err):
        return {"ok": False, "provider": provider, "model": model, "family": family,
                "error": {"kind": err.kind, "message": str(err)[:400],
                          "http_status": err.http_status, "raw": err.raw[:600]},
                "latency_ms": elapsed()}

    if not base or not key:
        return fail(GatewayError(KIND_AUTH, "缺少 base_url 或 api_key"))

    _exempt_provider_host_from_proxy(base)

    _dialect = dict(entry.get("request_dialect") or {})
    _use_stream = bool(_dialect.get("stream"))
    if _use_stream:
        _dialect.pop("stream", None)
        body = json.dumps({"model": model, "messages": messages, "temperature": temperature,
                           "max_tokens": max_tokens, "stream": True, **_dialect}).encode("utf-8")
    else:
        body = json.dumps({"model": model, "messages": messages,
                           "temperature": temperature,
                           "max_tokens": max_tokens, **_dialect}).encode("utf-8")
    req = request.Request(base.rstrip("/") + "/chat/completions", data=body,
                          headers={"Content-Type": "application/json",
                                   "Authorization": "Bearer " + str(key)})

    last = None
    for attempt in range(retries + 1):
        try:
            if _use_stream:
                payload = _aggregate_stream(req, timeout)
            else:
                with request.urlopen(req, timeout=timeout) as r:
                    payload = json.loads(r.read().decode("utf-8", "replace"))
            return normalize(payload, entry, elapsed())
        except error.HTTPError as e:
            raw = ""
            try:
                raw = e.read().decode("utf-8", "replace")
            except Exception:
                pass
            last = GatewayError(classify(e.code, raw),
                                "HTTP " + str(e.code) + " " + raw[:200].replace(chr(10), " "),
                                e.code, raw)
        except GatewayError as e:
            last = e
        except (error.URLError, socket.timeout, TimeoutError) as e:
            last = GatewayError(KIND_TIMEOUT, "超时或网络错误: " + str(e)[:200])
        except Exception as e:
            last = GatewayError(KIND_UNKNOWN, repr(e)[:200])

        if last.retryable() and attempt < retries:
            time.sleep(3 * (attempt + 1))
            continue
        break
    return fail(last)


def minimal_completion(entry, timeout=60):
    """注册门槛：必须真的完成一次最小 completion，返回规定结构才算 AVAILABLE。"""
    env = call(entry, [{"role": "user", "content": "只输出 JSON：{\"ok\":true}"}],
               temperature=0.0, max_tokens=32, timeout=timeout, retries=0)
    if not env["ok"]:
        return env
    text = env["content"].strip()
    try:
        obj = json.loads(text)
    except Exception:
        import re
        m = re.search(r"\{.*\}", text, re.S)
        obj = json.loads(m.group(0)) if m else None
    hit = isinstance(obj, dict) and obj.get("ok") is True
    return {"ok": bool(hit), "content": text[:200], "usage": env.get("usage"),
            "latency_ms": env.get("latency_ms"),
            "error": None if hit else {"kind": KIND_BAD_SHAPE,
                                       "message": "未按要求返回 JSON：{\"ok\":true}"}}

# ---------------- provider failure taxonomy + bounded retry（单一权威，位于 provider 边界） ----------------

TRANSIENT_MARKERS = ("empty_content", "RemoteDisconnected", "ConnectionResetError", "ConnectionAbortedError",
                     "IncompleteRead", "TimeoutError", "timed out", "timeout",
                     "Temporary failure", "URLError", "502", "503", "504",
                     # 连接被拒/端点未就绪属**可恢复**（本地端点可能正在重启）
                     "10061", "connection refused", "actively refused", "connectionrefused",
                     "connection aborted", "no connection could be made"    "remotedisconnected",
    "remote end closed connection",
    "connectionreset",
    "connection reset",
    "broken pipe",
    "eof occurred",
    "incompleteread",
    "connection closed",
)
PERMANENT_MARKERS = ("BAD_SHAPE", "invalid_api_key", "model_not_found",
                     "HTTP 400", "HTTP 401", "HTTP 403", "HTTP 404")

MAX_TRANSIENT_RETRIES = 2          # 每个 logical call 最多 3 次尝试（有界）
RETRY_BACKOFF_S = 1.5


def classify_provider_failure(exc):
    """transient / ambiguous（消息可能已到 provider 但无响应）/ permanent。"""
    msg = "%s: %s" % (type(exc).__name__, str(exc)[:300])
    low = msg.lower()
    for m in PERMANENT_MARKERS:
        if m.lower() in low:
            return "permanent", msg
    for m in TRANSIENT_MARKERS:
        if m.lower() in low:
            kind = ("ambiguous" if ("RemoteDisconnected" in msg or "IncompleteRead" in msg)
                    else "transient")
            return kind, msg
    return "permanent", msg        # 未知 ⇒ 不重试（fail-closed，避免 token 浪费）


def record_provider_attempt(provenance_path, rec):
    """provenance 必须**可见地**落盘：证据静默丢失违反系统契约，故此处不吞异常。"""
    if not provenance_path:
        return
    hist = []
    if os.path.exists(provenance_path):
        with open(provenance_path, encoding="utf-8") as f:
            hist = json.load(f) or []
    hist.append(rec)
    with open(provenance_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(hist, f, ensure_ascii=False, indent=2, default=str)


def call_with_bounded_retry(chatfn, agent, messages, provenance_path, temperature=0.3):
    """bounded at-least-once：transient/ambiguous 最多 2 次重试；permanent 立即上抛。

    不声称 exactly-once；失败尝试无本地/workspace 副作用；每次尝试留 provenance。
    """
    last = None
    for attempt in range(MAX_TRANSIENT_RETRIES + 1):
        try:
            # --- provider 调用有界性（**只保证 caller wait 有界**；不声称底层调用被终止）---
            # 已知限制：被放弃的调用可能仍在途（ambiguous / possible in-flight），因此：
            #   * 不声称 exactly-once；重试语义为 bounded at-least-once；
            #   * 网络层超时由现有 transport 的 urlopen(timeout=) 承担（见 call/chat 的 timeout 参数）；
            #   * 本守卫是第二道 caller 侧上界，超时按可重试失败处理并留 provenance。
            import os as _os
            _budget = int(_os.environ.get("DSH_PROVIDER_CALL_TIMEOUT", "240"))
            _box = {}

            def _run():
                try:
                    _box["out"] = chatfn(agent, messages, temperature=temperature)
                except BaseException as _e:      # noqa: BLE001 - 交给上层分类
                    _box["err"] = _e

            import threading as _th
            _t = _th.Thread(target=_run, daemon=True)
            _t.start()
            _t.join(_budget)
            if _t.is_alive():
                _box["err"] = TimeoutError("provider call exceeded %ds wall-clock budget" % _budget)
            if "err" in _box:
                raise _box["err"]
            out = _box.get("out")
            if attempt:
                record_provider_attempt(provenance_path, {
                    "event": "recovered", "attempt": attempt + 1,
                    "model": (agent or {}).get("model"), "provider": (agent or {}).get("provider")})
            return out
        except BaseException as e:                                  # noqa: BLE001
            cls, msg = classify_provider_failure(e)
            last = e
            record_provider_attempt(provenance_path, {
                "event": "provider_failure", "classification": cls, "attempt": attempt + 1,
                "max_attempts": MAX_TRANSIENT_RETRIES + 1,
                "model": (agent or {}).get("model"), "provider": (agent or {}).get("provider"),
                "error": msg})
            if cls == "permanent" or attempt >= MAX_TRANSIENT_RETRIES:
                raise
            time.sleep(RETRY_BACKOFF_S * (attempt + 1))
    raise last

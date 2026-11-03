"""Model Registry：AI 人才库。

注册门槛来自 2026-09-19 的实测教训：
  灵域的 /models 列出了 gpt-5.6、gpt-5.4，但 chat/completions 返回 404。
  => 「列表里有」不等于「能用」。
  => 因此任何模型必须真的完成过一次最小 completion，才能进入 AVAILABLE。
"""

import json
import os
import time

import gateway

ROOT = os.path.dirname(os.path.abspath(__file__))

UNVERIFIED = "UNVERIFIED"
AVAILABLE = "AVAILABLE"
DEGRADED = "DEGRADED"
UNAVAILABLE = "UNAVAILABLE"
COOLDOWN = "COOLDOWN"

FOUR_DIMENSIONS = ("capabilities", "family", "cost_tier", "health")


def load(path=None):
    with open(path or os.path.join(ROOT, "models.json"), "r", encoding="utf-8") as f:
        return json.load(f)


def save(doc, path=None):
    p = path or os.path.join(ROOT, "models.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)


def enrich(entry, env):
    e = dict(entry)
    e["base_url"] = env.get(entry.get("base_url_ref", ""), "")
    e["api_key"] = env.get(entry.get("key_ref", ""), "")
    e.setdefault("provider", entry.get("provider", "?"))
    e.setdefault("family", "?")
    return e


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def verify(entry, env, adapter=None, timeout=60):
    """注册门槛：真实跑一次最小 completion，通过才 AVAILABLE。就地更新 entry 并返回。"""
    fn = adapter or gateway.minimal_completion
    res = fn(enrich(entry, env), timeout=timeout)
    if res.get("ok"):
        entry["availability"] = AVAILABLE
        entry["status"] = AVAILABLE
        entry["last_error"] = None
        entry["last_latency_ms"] = res.get("latency_ms")
    else:
        err = res.get("error") or {}
        entry["availability"] = UNAVAILABLE
        entry["status"] = UNAVAILABLE
        entry["last_error"] = {"kind": err.get("kind"),
                               "message": (err.get("message") or "")[:300]}
        entry["raw_error"] = (err.get("raw") or "")[:600]
    entry["last_verified"] = now()
    return entry


def verify_all(doc, env, adapter=None, timeout=60, should_stop=None):
    """逐个验证；should_stop 返回 True 时立即停止（用于控制探测预算）。"""
    done = []
    for m in doc.get("models", []):
        if should_stop and should_stop(done):
            break
        verify(m, env, adapter=adapter, timeout=timeout)
        done.append(m)
    return doc


CRITIC_LOW_COST = "LOW_COST_ONLY"
ROLES = ("planner", "critic", "verifier", "worker")


def status_of(m):
    """availability 是规范字段，status 作为旧名兼容。

    语义边界：本函数只回答【能不能成功完成最小 API 调用】，
    绝不隐含【适合担任某角色】。角色资格看 role_eligible()。
    """
    return m.get("availability", m.get("status"))


def role_eligible(m, role, level=1):
    if status_of(m) != AVAILABLE:
        return False
    v = (m.get("role_eligibility") or {}).get(role)
    if v is True:
        return True
    if v == CRITIC_LOW_COST:
        return role in ("critic", "verifier") and int(level) <= 1
    return False


def available(doc, capability=None):
    out = []
    for m in doc.get("models", []):
        if status_of(m) != AVAILABLE:
            continue
        if capability and capability not in (m.get("capabilities") or []):
            continue
        out.append(m)
    return out


def eligible(doc, role, level=1, capability=None):
    return [m for m in available(doc, capability) if role_eligible(m, role, level)]


def families_available(doc):
    return sorted(set(m.get("family", "?") for m in available(doc)))


def mark_runtime_result(doc, model_id, ok, error_kind=None, cooldown_s=300):
    """运行期升降级：一次失败降 DEGRADED；429 进 COOLDOWN 并记到期时间。"""
    for m in doc.get("models", []):
        if m.get("model_id") != model_id and m.get("agent_id") != model_id:
            continue
        if ok:
            m["availability"] = AVAILABLE
            m["status"] = AVAILABLE
            m["consecutive_failures"] = 0
        else:
            m["consecutive_failures"] = int(m.get("consecutive_failures", 0)) + 1
            if error_kind == gateway.KIND_429_RATE:
                m["availability"] = COOLDOWN
                m["status"] = COOLDOWN
                m["cooldown_until"] = time.time() + cooldown_s
            else:
                m["availability"] = DEGRADED
                m["status"] = DEGRADED
        return m
    return None


def snapshot(doc):
    return {"total": len(doc.get("models", [])),
            "available": len(available(doc)),
            "families": families_available(doc),
            "by_status": {s: len([m for m in doc.get("models", []) if status_of(m) == s])
                          for s in (UNVERIFIED, AVAILABLE, DEGRADED, UNAVAILABLE, COOLDOWN)}}

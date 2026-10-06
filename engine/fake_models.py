"""离线测试替身：确定性的假模型。只用于测试与离线演示，绝不用于真实运行。

用 COBID_FAKE_MODELS=1 启用（见 vdc_resumable.main）。
它只做一件事：给同一段 messages 永远返回同一段内容 —— 这样"崩溃后重放"才可比对。
"""

import json

import vdc_lite

V1 = 'PLAN-V1: 直接返回 int(config.get("port") or 8080)'
V2 = 'PLAN-V2: v = config.get("port")，v is None 时用 8080，否则 int(v)'

MARK_V1 = "or 8080"


def _usage(text, user):
    return {"input": max(1, len(user) // 4), "output": max(1, len(text) // 4), "cached": 0}


def call(entry, messages, temperature=0.3, max_tokens=1500, retries=1, **kw):
    sysmsg = messages[0]["content"] if messages else ""
    user = messages[1]["content"] if len(messages) > 1 else ""
    if sysmsg == vdc_lite.SYS_PLAN:
        content = V1
    elif sysmsg == vdc_lite.SYS_REPAIR:
        content = V2
    elif sysmsg == vdc_lite.SYS_CRITIQUE:
        if MARK_V1 in user:
            content = json.dumps([{
                "claim": "port=0 会被 or 当成未设置，违反需求（0 是合法端口）",
                "affected_part": "get_port 的默认值处理",
                "severity": "major",
                "evidence": {"kind": "rule", "target": "no_placeholder"},
            }], ensure_ascii=False)
        else:
            content = "[]"
    elif sysmsg == vdc_lite.SYS_VERIFY:
        content = json.dumps({
            "verdict": "VALIDATED" if MARK_V1 in user else "REJECTED",
            "reason": "离线替身判定：方案里仍然带着 or 默认值" if MARK_V1 in user else "修订后该缺陷不再成立",
        }, ensure_ascii=False)
    else:
        content = "{}"
    return {"ok": True, "provider": "fake", "model": entry.get("model"),
            "family": entry.get("family"), "content": content, "tool_calls": None,
            "usage": _usage(content, user), "latency_ms": 1}


def install():
    import gateway
    gateway.call = call
    return call

"""判别实验：同一 critic 请求经本地 xray 代理 vs 直连，是否为 60s 硬切/挂起的成因。

只读探针：不改配置、不改代码、不打印任何 secret。用法：
  python _probe_direct_transport.py <variant.json>
variant.json = [{"tag":..., "base_ref":"LINGYU_BASE_URL", "key_ref":"LINGYU_API_KEY",
                 "model":"gpt-5.5", "dialect":{...}, "max_tokens":8000, "scheme_frac":1.0}]
"""
import io
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SYS_CRITIQUE = None


def load_env():
    p = os.path.join(HERE, ".env")
    env = dict(os.environ)
    if os.path.exists(p):
        for ln in io.open(p, encoding="utf-8"):
            ln = ln.strip()
            if not ln or ln.startswith("#") or "=" not in ln:
                continue
            k, v = ln.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def planner_scheme(run_root):
    import glob
    calls = glob.glob(os.path.join(run_root, "vdc", "run", "*", "calls", "*.json"))
    best = ""
    for p in calls:
        j = json.load(io.open(p, encoding="utf-8"))
        if j.get("agent_id") == "deepseek-chat" and len(str(j.get("content") or "")) > len(best):
            best = str(j["content"])
    return best


def probe(cfg, env):
    sys.path.insert(0, HERE)
    import vdc_lite
    task = ("在隔离的 CoBid-Desk workspace 中，为 Project Runner 实现正式 CLI：支持 --objective / "
            "--source-project-path / --run-root / --run-id；--help 返回 0；source 不存在时非零退出并给出明确错误；"
            "复用已有 ProjectRunner 与 canonical composition；AUTO_APPLY_TO_SOURCE=false；增加自动化测试；"
            "不得复制 Orchestrator/ReviewGate/terminal authority；不得破坏现有 regression。")
    scheme = planner_scheme(cfg["run_root"])
    frac = float(cfg.get("scheme_frac", 1.0))
    if frac < 1.0:
        scheme = scheme[:int(len(scheme) * frac)]
    body = {"model": cfg["model"], "messages": [
        {"role": "system", "content": vdc_lite.SYS_CRITIQUE},
        {"role": "user", "content": "任务：" + task + "\n\n待审方案：" + scheme}],
        "temperature": 0.3, "max_tokens": int(cfg.get("max_tokens", 8000))}
    body.update(cfg.get("dialect") or {})
    base = env[cfg["base_ref"]].rstrip("/")
    url = base + "/chat/completions"
    req = urllib.request.Request(url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + env[cfg["key_ref"]]})
    direct = bool(cfg.get("direct"))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if direct else urllib.request.build_opener()
    t0 = time.time()
    out = {"tag": cfg["tag"], "direct": direct, "prompt_chars": len(scheme), "proxy_env": env.get("HTTPS_PROXY")}
    try:
        r = opener.open(req, timeout=cfg.get("timeout", 300))
        raw = r.read().decode("utf-8", "replace")
        out["http"] = r.status
    except Exception as e:
        out["error"] = type(e).__name__ + ": " + str(e)[:200]
        out["total_s"] = round(time.time() - t0, 2)
        return out
    out["total_s"] = round(time.time() - t0, 2)
    try:
        j = json.loads(raw)
        ch = (j.get("choices") or [{}])[0]
        msg = ch.get("message") or {}
        out["shape"] = "json"
        out["finish_reason"] = ch.get("finish_reason")
        out["content_len"] = len(str(msg.get("content") or ""))
        out["reasoning_len"] = len(str(msg.get("reasoning_content") or ""))
        out["usage"] = j.get("usage")
    except Exception:
        out["shape"] = "sse"
        content, reasoning, done, fin = [], [], False, None
        for ln in raw.splitlines():
            ln = ln.strip()
            if not ln.startswith("data:"):
                continue
            d = ln[5:].strip()
            if d == "[DONE]":
                done = True
                break
            try:
                j = json.loads(d)
            except Exception:
                continue
            ch = (j.get("choices") or [{}])[0]
            dl = ch.get("delta") or {}
            content.append(str(dl.get("content") or ""))
            reasoning.append(str(dl.get("reasoning_content") or ""))
            fin = ch.get("finish_reason") or fin
        out["shape"] = "sse"
        out["done_seen"] = done
        out["finish_reason"] = fin
        out["content_len"] = len("".join(content))
        out["reasoning_len"] = len("".join(reasoning))
        out["raw_tail"] = raw[-160:]
    return out


def main():
    cfg = json.load(io.open(sys.argv[1], encoding="utf-8"))
    if isinstance(cfg, dict):
        cfg = [cfg]
    env = load_env()
    for c in cfg:
        print(json.dumps(probe(c, env), ensure_ascii=False))


if __name__ == "__main__":
    main()

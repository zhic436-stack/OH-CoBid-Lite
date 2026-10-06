"""TEMP PROBE（POST_PHASE4B_DEBT：closure 前删除）：定位 glm critic EMPTY_CONTENT。

问题（r168，逐字）：critic_errors=[{"agent_id":"glm-4-flash","error":"EMPTY_CONTENT: message.content 为空且无 tool_calls"}]
且 `_empty_debug.jsonl` 显示该响应的 message.content 为空字符串、reasoning_content 非空。

本探针用 r168 的**同一** critic 请求（同一 SYS_CRITIQUE + 同一 objective + 同一 8492 字符 scheme），
只改变 transport/方言，机械记录：
  http / duration / ttfc / chunks / content_len / reasoning_len / finish_reason / usage / delta key union

判定目标：
  (1) 是"上游把整段输出放进 reasoning_content（thinking 未关闭）"，
      还是 (2) "streaming 聚合丢 content 的 bug"；
  (3) 该中转是否接受 thinking={"type":"disabled"}（与 deepseek 部署方言一致）。
不打印任何 secret；不写任何 canonical 产物。
"""
import io
import json
import os
import sys
import time
import urllib.request as request
import urllib.error as error

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import vdc_lite  # noqa: E402


def load_env():
    env = {}
    with io.open(os.path.join(ROOT, ".env"), "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def _agg_stream(r, t0, show=200):
    """返回 (content_len, reasoning_len, finish, usage, ttfc, chunks, keys, head)."""
    content, reasoning = [], []
    finish, usage, ttfc, chunks = None, None, None, 0
    keys = set()
    raw_lines = []
    for raw in r:
        s = raw.decode("utf-8", "replace").strip()
        if not s.startswith("data:"):
            continue
        if ttfc is None:
            ttfc = round(time.time() - t0, 2)
        chunks += 1
        data = s[5:].strip()
        if data == "[DONE]":
            break
        try:
            j = json.loads(data)
        except Exception:
            continue
        raw_lines.append(data[:400])
        if j.get("usage"):
            usage = j["usage"]
        ch = (j.get("choices") or [{}])[0]
        d = ch.get("delta") or {}
        keys.update(d.keys())
        if d.get("content"):
            content.append(d["content"])
        if d.get("reasoning_content"):
            reasoning.append(d["reasoning_content"])
        if ch.get("finish_reason"):
            finish = ch["finish_reason"]
    c, rg = "".join(content), "".join(reasoning)
    return (len(c), len(rg), finish, usage, ttfc, chunks, sorted(keys),
            c[:show].replace("\n", " "))


def one(tag, base, key, model, messages, dialect, max_tokens=8000, timeout=180):
    body = {"model": model, "messages": messages, "temperature": 0.3,
            "max_tokens": max_tokens, **dialect}
    use_stream = bool(dialect.get("stream"))
    data = json.dumps(body).encode("utf-8")
    req = request.Request(base.rstrip("/") + "/chat/completions", data=data,
                          headers={"Content-Type": "application/json",
                                   "Authorization": "Bearer " + key})
    t0 = time.time()
    out = {"tag": tag, "dialect": dialect, "max_tokens": max_tokens}
    try:
        with request.urlopen(req, timeout=timeout) as r:
            if use_stream:
                (cl, rl, fin, usg, ttfc, ch, keys, head) = _agg_stream(r, t0)
            else:
                j = json.loads(r.read().decode("utf-8", "replace"))
                m = ((j.get("choices") or [{}])[0].get("message") or {})
                c, rg = m.get("content") or "", m.get("reasoning_content") or ""
                cl, rl = len(c), len(rg)
                fin = (j.get("choices") or [{}])[0].get("finish_reason")
                usg, ttfc, ch = j.get("usage"), None, None
                keys = sorted(m.keys())
                head = c[:200].replace("\n", " ")
        out.update({"ok": True, "total_s": round(time.time() - t0, 2), "ttfc_s": ttfc,
                    "chunks": ch, "content_len": cl, "reasoning_len": rl,
                    "finish_reason": fin, "usage": usg, "delta_keys": keys,
                    "content_head": head})
    except error.HTTPError as e:
        out.update({"ok": False, "http_status": e.code,
                    "body": e.read().decode("utf-8", "replace")[:300],
                    "total_s": round(time.time() - t0, 2)})
    except Exception as e:
        out.update({"ok": False, "error": "%s: %s" % (type(e).__name__, str(e)[:160]),
                    "total_s": round(time.time() - t0, 2)})
    print(json.dumps(out, ensure_ascii=False))
    sys.stdout.flush()
    return out


def main():
    env = load_env()
    base = env.get("ZHIPU_BASE_URL", "")
    key = env.get("ZHIPU_API_KEY", "")
    if not base or not key:
        print(json.dumps({"ok": False, "error": "missing ZHIPU_BASE_URL/ZHIPU_API_KEY"}))
        return 2
    run = r"D:\CoBid-ProjectRuns\phase4b-r168\PHASE4B-R168-REAL-PROJECT-001"
    pr = json.load(io.open(os.path.join(run, "pipeline-result.json"), encoding="utf-8"))
    objective = pr["objective"]
    vrd = pr["vdc_run_dir"]
    calls = os.path.join(vrd, "calls")
    cj = json.load(io.open(os.path.join(calls, os.listdir(calls)[0]), encoding="utf-8"))
    scheme = cj["content"]
    prompt = "任务：" + objective + chr(10) + chr(10) + "待审方案：" + scheme
    messages = [{"role": "system", "content": vdc_lite.SYS_CRITIQUE},
                {"role": "user", "content": prompt}]
    print(json.dumps({"probe": "glm-critic-transport", "model": "glm-5.3-flash",
                      "sys_chars": len(vdc_lite.SYS_CRITIQUE),
                      "prompt_chars": len(prompt), "scheme_chars": len(scheme),
                      "objective_chars": len(objective)}, ensure_ascii=False))
    sys.stdout.flush()
    if len(sys.argv) > 1:
        if os.path.exists(sys.argv[1]):
            with io.open(sys.argv[1], "r", encoding="utf-8") as f:
                variants = json.load(f)
        else:
            variants = json.loads(sys.argv[1])
    else:
        variants = [["A_stream_current", {"stream": True}, 8000]]
    for v in variants:
        tag, dialect = v[0], v[1]
        mt = v[2] if len(v) > 2 else 8000
        one(tag, base, key, "glm-5.3-flash", messages, dict(dialect), max_tokens=mt)
    return 0


if __name__ == "__main__":
    sys.exit(main())

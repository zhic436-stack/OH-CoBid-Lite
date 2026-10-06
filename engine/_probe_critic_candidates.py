"""TEMP PROBE（POST_PHASE4B_DEBT：closure 前删除）：在部署 ~60s 单响应上限下，谁能完成整份方案评审。

背景（逐字证据，r168 探针）：
  glm-5.3-flash + 8492 字符方案（真实 critic 请求）→ 无论 max_tokens=8000/16000/32000，
  一律在 ~61s 被切断：content_len=0、reasoning_len=19k~24k、finish_reason=null、usage=null。
  ⇒ 该中转对单次响应有约 60s 硬上限；glm-5.3-flash 强制深度思考（thinking disabled → HTTP 400
    "当前模型必须开启深度思考"），其思考阶段本身 >60s ⇒ 结构上无法在本部署承担整份方案评审。

本探针只测"同一 critic contract（同 SYS_CRITIQUE、同 objective、同 scheme）下各物理模型能否<60s 完成"，
用于选择合法重绑；不做 benchmark，不打印 secret。
用法：python _probe_critic_candidates.py <variants.json|json-literal>
变体：[tag, model, BASE_REF, KEY_REF, dialect, max_tokens, scheme_frac]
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


def agg_stream(r, t0):
    content, reasoning = [], []
    finish, usage, ttfc, chunks = None, None, None, 0
    done = False
    keys = set()
    for raw in r:
        s = raw.decode("utf-8", "replace").strip()
        if not s.startswith("data:"):
            continue
        if ttfc is None:
            ttfc = round(time.time() - t0, 2)
        chunks += 1
        data = s[5:].strip()
        if data == "[DONE]":
            done = True
            break
        try:
            j = json.loads(data)
        except Exception:
            continue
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
    return len(c), len(rg), finish, usage, ttfc, chunks, sorted(keys), done, c[:200].replace("\n", " ")


def one(tag, base, key, model, messages, dialect, max_tokens, timeout=120):
    body = {"model": model, "messages": messages, "temperature": 0.3,
            "max_tokens": max_tokens, **dialect}
    use_stream = bool(dialect.get("stream"))
    req = request.Request(base.rstrip("/") + "/chat/completions",
                          data=json.dumps(body).encode("utf-8"),
                          headers={"Content-Type": "application/json",
                                   "Authorization": "Bearer " + key})
    t0 = time.time()
    out = {"tag": tag, "model": model, "dialect": dialect, "max_tokens": max_tokens}
    try:
        with request.urlopen(req, timeout=timeout) as r:
            if use_stream:
                (cl, rl, fin, usg, ttfc, ch, keys, done, head) = agg_stream(r, t0)
                out.update({"ext": "sse", "content_len": cl, "reasoning_len": rl,
                            "finish_reason": fin, "usage": usg, "ttfc_s": ttfc,
                            "chunks": ch, "delta_keys": keys, "done_seen": done,
                            "content_head": head})
            else:
                j = json.loads(r.read().decode("utf-8", "replace"))
                cc = (j.get("choices") or [{}])[0]
                m = cc.get("message") or {}
                c, rg = m.get("content") or "", m.get("reasoning_content") or ""
                out.update({"ext": "json", "content_len": len(c), "reasoning_len": len(rg),
                            "finish_reason": cc.get("finish_reason"), "usage": j.get("usage"),
                            "msg_keys": sorted(m.keys()),
                            "content_head": c[:200].replace("\n", " ")})
        out.update({"ok": True, "total_s": round(time.time() - t0, 2)})
    except error.HTTPError as e:
        out.update({"ok": False, "http_status": e.code,
                    "body": e.read().decode("utf-8", "replace")[:260],
                    "total_s": round(time.time() - t0, 2)})
    except Exception as e:
        out.update({"ok": False, "error": "%s: %s" % (type(e).__name__, str(e)[:160]),
                    "total_s": round(time.time() - t0, 2)})
    print(json.dumps(out, ensure_ascii=False))
    sys.stdout.flush()
    return out


def main():
    env = load_env()
    run = r"D:\CoBid-ProjectRuns\phase4b-r168\PHASE4B-R168-REAL-PROJECT-001"
    pr = json.load(io.open(os.path.join(run, "pipeline-result.json"), encoding="utf-8"))
    objective = pr["objective"]
    calls = os.path.join(pr["vdc_run_dir"], "calls")
    scheme = json.load(io.open(os.path.join(calls, os.listdir(calls)[0]),
                               encoding="utf-8"))["content"]
    if len(sys.argv) > 1:
        variants = (json.load(io.open(sys.argv[1], encoding="utf-8"))
                    if os.path.exists(sys.argv[1]) else json.loads(sys.argv[1]))
    else:
        variants = [["glm_full", "glm-5.3-flash", "ZHIPU_BASE_URL", "ZHIPU_API_KEY",
                     {"stream": True}, 8000, 1.0]]
    for v in variants:
        tag, model, bref, kref, dialect, mt, frac = (list(v) + [1.0])[:7]
        kind = v[7] if len(v) > 7 else "critic"
        sc = scheme if float(frac) >= 1.0 else scheme[:int(len(scheme) * float(frac))]
        if kind == "judge":
            claim = ("方案声称自动化测试已覆盖 AUTO_APPLY_TO_SOURCE=false，"
                     "但所列测试全部 pass 且未实际断言该行为。")
            ev = {"kind": "command", "cmd": "python -m pytest -q tests/test_cli.py",
                  "exit": 0, "stdout": "3 passed in 0.41s",
                  "target": "tests/test_cli.py"}
            prompt = ("任务：" + objective + chr(10) + chr(10)
                      + "被异议的方案：" + sc + chr(10) + chr(10)
                      + "异议：" + claim + chr(10) + chr(10)
                      + "程序执行证据的原始结果：" + json.dumps(ev, ensure_ascii=False))
            sysmsg = vdc_lite.SYS_VERIFY
        else:
            prompt = "任务：" + objective + chr(10) + chr(10) + "待审方案：" + sc
            sysmsg = vdc_lite.SYS_CRITIQUE
        msgs = [{"role": "system", "content": sysmsg},
                {"role": "user", "content": prompt}]
        print(json.dumps({"variant": tag, "kind": kind, "prompt_chars": len(prompt),
                          "scheme_chars": len(sc)}))
        sys.stdout.flush()
        base, key = env.get(bref, ""), env.get(kref, "")
        if not base or not key:
            print(json.dumps({"tag": tag, "ok": False, "error": "missing %s/%s" % (bref, kref)}))
            continue
        one(tag, base, key, model, msgs, dict(dialect), mt)
    return 0


if __name__ == "__main__":
    sys.exit(main())

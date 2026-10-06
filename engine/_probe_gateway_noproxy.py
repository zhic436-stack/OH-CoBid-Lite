"""验证部署级 transport 修复：no_proxy 豁免 provider host ⇒ 走 canonical gateway.call 的长调用能否完整结束。

只读探针：不改任何文件、不打印 secret。
用法：python _probe_gateway_noproxy.py <mode>   mode = noproxy | proxy
"""
import io
import json
import os
import sys
import time
import glob

HERE = os.path.dirname(os.path.abspath(__file__))
MODE = sys.argv[1] if len(sys.argv) > 1 else "noproxy"
HOST = "lingyuapi.com"
if MODE == "noproxy":
    cur = os.environ.get("no_proxy", "")
    os.environ["no_proxy"] = (cur + "," + HOST).strip(",")
    os.environ["NO_PROXY"] = os.environ["no_proxy"]
else:
    os.environ.pop("no_proxy", None)

sys.path.insert(0, HERE)
os.chdir(HERE)
import gateway  # noqa: E402
import registry  # noqa: E402
import vdc_lite  # noqa: E402

_env = vdc_lite.load_env()
for _k, _v in (_env or {}).items():
    if isinstance(_v, str):
        os.environ.setdefault(_k, _v)

RUN = r"D:\CoBid-ProjectRuns\phase4b-r169\PHASE4B-R169-REAL-PROJECT-001"
scheme = ""
for p in glob.glob(os.path.join(RUN, "vdc", "run", "*", "calls", "*.json")):
    j = json.load(io.open(p, encoding="utf-8"))
    if j.get("agent_id") == "deepseek-chat" and len(str(j.get("content") or "")) > len(scheme):
        scheme = str(j["content"])
task = ("在隔离的 CoBid-Desk workspace 中，为 Project Runner 实现正式 CLI：支持 --objective / "
        "--source-project-path / --run-root / --run-id；--help 返回 0；source 不存在时非零退出并给出明确错误；"
        "复用已有 ProjectRunner 与 canonical composition；AUTO_APPLY_TO_SOURCE=false；增加自动化测试；"
        "不得复制 Orchestrator/ReviewGate/terminal authority；不得破坏现有 regression。")
doc = registry.load()
entry = None
for m in doc["models"]:
    if m.get("agent_id") == "gpt-5.5":
        entry = {"model": m.get("model"), "family": m.get("family"), "provider": m.get("provider"),
                 "base_url": _env.get(m.get("base_url_ref"), ""), "api_key": _env.get(m.get("key_ref"), ""),
                 "request_dialect": dict(m.get("request_dialect") or {})}
print("mode:", MODE, "| no_proxy env:", os.environ.get("no_proxy"), "| dialect:", json.dumps(entry.get("request_dialect"), ensure_ascii=False),
      "| scheme_chars:", len(scheme))
t0 = time.time()
res = gateway.call(entry, [{"role": "system", "content": vdc_lite.SYS_CRITIQUE},
                           {"role": "user", "content": "任务：" + task + "\n\n待审方案：" + scheme}],
                   temperature=0.3, max_tokens=8000, timeout=300, retries=1)
print("elapsed:", round(time.time() - t0, 2))
print("ok:", res.get("ok"), "| error:", json.dumps(res.get("error"), ensure_ascii=False)[:300])
print("content_len:", len(str(res.get("content") or "")), "| usage:", json.dumps(res.get("usage"), ensure_ascii=False))
print("content_head:", str(res.get("content"))[:220].replace("\n", " "))

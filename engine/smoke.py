"""连通性 + 结构化输出 smoke test：每个 agent 只调一次，不重试不纠缠。"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vdc_lite as vdc


def main():
    with open(os.path.join(vdc.ROOT, "vdc_config.json"), "r", encoding="utf-8") as f:
        cfg = json.load(f)
    agents = vdc.load_agents(cfg, vdc.load_env())
    ids = [cfg["planner"]] + list(cfg["critics"]) + list(cfg["verifiers"])
    seen = []
    for i in ids:
        if i not in seen:
            seen.append(i)
    ok = 0
    for i in seen:
        a = agents[i]
        try:
            txt, usage = vdc.chat(a, [{"role": "user",
                                       "content": "只输出 JSON：{\"ok\":true}"}], max_tokens=32)
            got = vdc.parse_json(txt)
            hit = isinstance(got, dict) and got.get("ok") is True
            ok += 1 if hit else 0
            print(("PASS " if hit else "WARN ") + i + " (" + a["model"] + ") -> "
                  + repr(got) + "  usage=" + str(usage))
        except Exception as e:
            print("FAIL " + i + " (" + a["model"] + ") -> " + str(e)[:160])
            try:
                raw = vdc.raw_probe(a)
                print("     原始响应: " + raw[:400])
            except Exception as e2:
                print("     原始响应也拿不到: " + str(e2)[:160])
    print(str(ok) + "/" + str(len(seen)) + " 结构化输出通过")


if __name__ == "__main__":
    main()

"""按预算逐个验证 UNVERIFIED 模型，把结果写回 models.json。

预算默认 2：默认不做模型选型的探索性测试（避免重演「测试黑洞」）。
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gateway
import registry

ROOT = os.path.dirname(os.path.abspath(__file__))


def load_env():
    env = {}
    with open(os.path.join(ROOT, ".env"), "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def main():
    budget = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    doc = registry.load()
    env = load_env()
    targets = [m for m in doc["models"] if registry.status_of(m) == registry.UNVERIFIED]
    if not targets:
        print("没有 UNVERIFIED 的模型")
        return
    print("待验证 " + str(len(targets)) + " 个，预算 " + str(budget))

    done = []

    def stop(_):
        return len(done) >= budget

    def counting_adapter(ent, timeout=60):
        res = gateway.minimal_completion(ent, timeout=timeout)
        tag = "PASS" if res.get("ok") else "FAIL"
        err = (res.get("error") or {})
        print("  " + tag + " " + ent["model_id"] + " (" + ent.get("family", "?") + ")"
              + ("" if res.get("ok") else "  kind=" + str(err.get("kind"))
                 + "  " + str(err.get("message"))[:120]))
        done.append(ent["model_id"])
        return res

    for m in targets:
        if stop(done):
            break
        registry.verify(m, env, adapter=counting_adapter)

    registry.save(doc)
    print("");
    print("人才库快照：" + json.dumps(registry.snapshot(doc), ensure_ascii=False))
    print("已写回 models.json")


if __name__ == "__main__":
    main()

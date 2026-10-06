"""装配层 V1-V5 一键验证（0 次模型调用）。用法：python verify_assembly_v1_v5.py"""

import json
import os
import sys

import assembly_checks as ac
import l3_fixtures as fx

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
OUT_PATH = os.path.join(OUT_DIR, "l3_assembly_v1_v5_verdict.json")


def main():
    pairs = fx.synthetic_trajectory(200)
    gates = ac.run_assembly_gates(pairs, fx.TEST_POLICY_BOUNDED)
    s = ac.summary(gates)
    report = {
        "title": "L3 @3 装配层 V1-V5",
        "evidence_class": "offline_assembly_fixture",
        "claims_about_real_runs": False,
        "note": "全部数字来自确定性合成轨迹（l3_fixtures），0 次模型调用；"
                "本层验「状态是否真的进入 messages 且未被篡改」，不产出任何收益结论。",
        "pack": "layered-context@3",
        "renderer": "epoch-segment-v1",
        "steps": len(pairs),
        "gates": gates,
        "verdict": s["verdict"],
        "failed": s["failed"],
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, sort_keys=True)
    for g in gates:
        print("%-3s %-34s %s" % (g["id"], g["name"], g["verdict"]))
    print("VERDICT:", report["verdict"])
    print("written:", OUT_PATH)
    return 0 if s["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())

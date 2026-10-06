"""structural metrics 一键计算（0 次模型调用）。用法：python verify_structural_metrics.py

★ 输出**两个尾窗臂**，因为 renderer_state_fact_ratio 单独读会误导：
  mandatory_only = 夹具策略（没有 observation_tail 配置 ⇒ 尾部只剩 mandatory 两条）→ ratio 天然很高；
  realistic_tail = 加上接近真实 v1 的尾窗（max_items=8 / 2000 token 预算）→ ratio 会掉下来。
  两个臂放在一起，才能回答「是 epoch 设计失败，还是 tail 太重」。
"""

import copy
import json
import os
import sys

import l3_fixtures as fx
import structural_metrics as sm

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
OUT_PATH = os.path.join(OUT_DIR, "l3_structural_metrics.json")

REALISTIC_TAIL = {"observation_tail": {"max_items": 8, "estimated_token_budget": 2000}}


def _arm(policy):
    p = copy.deepcopy(policy)
    p.update(REALISTIC_TAIL)
    return p


def main():
    pairs = fx.synthetic_trajectory(200)
    arms = {
        "mandatory_only": sm.measure(pairs, fx.TEST_POLICY_BOUNDED),
        "realistic_tail": sm.measure(pairs, _arm(fx.TEST_POLICY_BOUNDED)),
    }
    rep = {
        "title": "L3 @3 structural metrics（13 项分开报，不给综合分）",
        "evidence_class": "offline_fixture",
        "claims_about_real_runs": False,
        "note": "合成轨迹、0 API。只说明机制/装配的性质，**不构成任何收益结论**。"
                "真实收益指标（recon_rate / progress / calls / evidence）离线一律 unknown。",
        "policy_used": fx.TEST_POLICY_BOUNDED,
        "arms": arms,
        "how_to_read": [
            "1) 先看 tail_burden：若历史仍主要压在 tail 上，说明结构没变，ratio 再高也没意义；",
            "2) 再看 renderer_state_fact_ratio：它只是归因，高不等于好（压缩过度会让模型重新读文件）；",
            "3) state_reconstruction_cost 不是收益，只回答「L3 替代了多少历史负担」；",
            "4) 任何一项都不得单独用来宣布成功。",
        ],
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2, sort_keys=True)
    for arm, r in arms.items():
        print("== %s ==" % arm)
        for name in sm.METRIC_NAMES:
            print("  %-34s %s" % (name, r["metrics"][name]["value"]))
        print("  tail_burden:", json.dumps(r["attribution"]["tail_burden"], ensure_ascii=False))
    print("no_combined_score:", arms["mandatory_only"]["attribution"]["no_combined_score"])
    print("written:", OUT_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())

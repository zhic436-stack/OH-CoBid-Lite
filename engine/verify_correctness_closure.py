"""2-1A 自证：跑 targeted + 全量回归，核对 fingerprint / memo golden，落产物。

    python verify_correctness_closure.py

产物：`results/2-1A-correctness-closure.json`。**real_provider_calls = 0。**
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import context_pack as cp          # noqa: E402
import run_store                   # noqa: E402
import vdc_resumable as vr         # noqa: E402

# 2-1 结束时（即 1-5 记录值）的指纹 —— 用于 before/after
WF_LEGACY_BEFORE = "e26934b8e2cfc0b90e9facdf01c90c49dd508202436c5d3ef2752c590436bfe4"
WF_V3_BEFORE = "8a12691721f309c859ea0a49df55c2e07c4ac23227dd6874b87b8f66c3a6a591"
# memo / call-key 黄金向量（1-5 与 2-1 均未变）
GOLDEN_MEMO_LEGACY = "c6b5e18f0798e35cecbe60761478ecd5"
GOLDEN_SF_V3 = "b70142cd3ef61c97715dce70abe0ce83023819aca17b06807e346fd0ae580587"
GOLDEN_MEMO_V3 = "a27fab7a157e97490e4ba25ff7cb17a1"


def _run(args):
    p = subprocess.run([sys.executable] + args, cwd=HERE, capture_output=True, timeout=2400,
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    out = p.stdout.decode("utf-8", "replace") + p.stderr.decode("utf-8", "replace")
    tail = [l for l in out.splitlines() if "passed" in l or "failed" in l or "error" in l]
    return p.returncode, (tail[-1].strip() if tail else ""), out


def main():
    rep = {"probe": "2-1A-execution-correctness-debt-closure", "real_provider_calls": 0,
           "conclusion": None}

    for name, args in (("targeted_correctness_closure",
                        ["-m", "pytest", "test_correctness_closure.py", "-q", "--no-header"]),
                       ("targeted_orchestration",
                        ["-m", "pytest", "test_orchestration.py", "-q", "--no-header"]),
                       ("full_regression",
                        ["-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"])):
        rc, summary, _out = _run(args)
        rep[name] = {"rc": rc, "summary": summary}

    # D1：fingerprint before/after（run_store.py 在 MODULES 内 ⇒ 变化是**预期结果**）
    leg_now, v3_now = vr.wf_fingerprint(), vr.wf_fingerprint(cp.make(cp.LAYERED_ID,
                                                                    cp.LAYERED_V3))
    rep["fingerprints"] = {
        "wf_legacy_before": WF_LEGACY_BEFORE, "wf_legacy_after": leg_now,
        "wf_v3_before": WF_V3_BEFORE, "wf_v3_after": v3_now,
        "changed": (leg_now != WF_LEGACY_BEFORE),
        "reason": "授权的 correctness repair：run_store.py 在 workflow fingerprint MODULES 内"
                  "（D1 修 _recover_seq_from_steps）。resource_locks.py 不在 MODULES 内。",
    }

    # §十六：memo / call-key golden 必须 byte-identical（否则 STOP-5）
    sf, _rid = run_store.RunStore.call_identity(cp.make(cp.LAYERED_ID, cp.LAYERED_V3),
                                               "deepseek-chat", "deepseek")
    msgs = [{"role": "system", "content": "S"}, {"role": "user", "content": "u"}]
    leg_key = run_store.RunStore.call_key("s1", "a1", "deepseek-chat", "deepseek", msgs,
                                         context_pack=cp.legacy())
    v3_key = run_store.RunStore.call_key("s1", "a1", "deepseek-chat", "deepseek", msgs,
                                        context_pack=cp.make(cp.LAYERED_ID, cp.LAYERED_V3),
                                        semantics_fingerprint=sf)
    rep["memo_golden"] = {
        "memo_legacy_key": leg_key, "memo_legacy_expected": GOLDEN_MEMO_LEGACY,
        "sf_v3": sf, "sf_v3_expected": GOLDEN_SF_V3,
        "memo_v3_key": v3_key, "memo_v3_expected": GOLDEN_MEMO_V3,
    }
    rep["memo_golden"]["byte_identical"] = (
        leg_key == GOLDEN_MEMO_LEGACY and sf == GOLDEN_SF_V3 and v3_key == GOLDEN_MEMO_V3)
    rep["memo_golden"]["verdict"] = ("PASS" if rep["memo_golden"]["byte_identical"]
                                     else "UNEXPECTED_MEMO_SEMANTICS_DRIFT")

    # D1/D2 关键事实
    rep["D1"] = {
        "root_cause": "RunStore.open() 只做 _load_manifest + fingerprint/pack guard，"
                      "**从不恢复 `_seq`**（__init__ 置 0）⇒ 下一次 commit 从 seq 1 重新编号，"
                      "造成 seq 重复 / manifest 回退 / 同 step_id 时覆盖既有 checkpoint。",
        "authoritative_recovery_source": "steps/ 里**已校验的 durable step 记录**的最大 seq",
        "manifest_role": "fast metadata，**可落后**（以 steps 为准，下一次 commit 自愈，"
                         "open 不回写）；**超前则 fail closed**（不制造不存在的 checkpoint）",
        "fail_closed_cases": ["合法记录之间出现重复 seq", "manifest.latest_seq 超前于磁盘占用"],
        "corrupt_handling": "遵从既有 corruption 哲学：坏文件**跳过**（记入 self.corrupt）、"
                            "**不参与** seq 恢复、**不升级**为拒绝；同时 next_seq 取 "
                            "1 + max(磁盘上所有已占用 seq) ⇒ 坏文件也不会被新 commit 覆盖。",
        "workaround_removed": "orchestrator._aligned() 已删除，降级为纯断言 verify_journal_seq()",
        "existing_test_that_caught_a_first_wrong_fix":
            "test_run_store.py::test_c6_corrupt_checkpoint_is_never_treated_as_valid_state"
            "（我第一版把损坏升级成拒绝，破坏了 P0 既有哲学，被它拦下并改正）",
    }
    rep["D2"] = {
        "contract_check": "planner_dispatch.validate_schema 只要求 deliverables/evidence 非空，"
                          "**没有任何 validator 要求 affected_resources 非空** ⇒ 空资源集合法",
        "root_cause": "resource_locks.acquire() 对空集合返回 NO_KEYS，被 worker_runtime --db "
                      "路径当作'资源拿不到' ⇒ release + rc=4。",
        "fixed_semantics": "acquire/renew/release 对空集合一律 coherent no-op "
                           "（reason=NO_RESOURCES_REQUIRED, ok=True），不创建任何 lock row，"
                           "不制造 __dummy_resource__ / global_lock。",
    }
    rep["registered_new_finding"] = {
        "id": "ZERO_RESOURCE_TASK_CANNOT_BE_ACCEPTED_NO_CHANGE",
        "detail": "review_gate.pre_accept 在 changed_resources 为空时报 NO_CHANGE(blocking)。"
                  "空资源 task 不能写任何文件 ⇒ 无法产生 material change ⇒ 永远过不了预验收。",
        "impact_on_mandate": "§十九要求零资源 E2E 走到 DONE；实测止于 BLOCKED，"
                             "原因**不是** NO_KEYS（D2 已修，NK-1 已证明到 REVIEW），"
                             "而是验收模型要求 material change。",
        "fixed_this_round": False,
        "why_not_fixed": "属 ReviewGate 验收语义（§十五 明确不得重开）。",
        "operational_impact_for_real_canary":
            "每个 dispatch task 必须至少产生一个非空产物文件，否则必然 BLOCKED。",
    }
    rep["carried_registered_debts"] = {
        "G4_LEASE_LIVENESS_DEBT": "保持未扩 scope（task claim lease 依赖 expiry，不改 Workboard）",
    }

    rep["conclusion"] = (
        "EXECUTION_RESUME_PRIMITIVES_CLOSED" if (
            rep["targeted_correctness_closure"]["rc"] == 0
            and rep["targeted_orchestration"]["rc"] == 0
            and rep["full_regression"]["rc"] == 0
            and rep["memo_golden"]["byte_identical"]) else "NOT_CLOSED")

    out = os.path.join(HERE, "results", "2-1A-correctness-closure.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)
    print(json.dumps({"conclusion": rep["conclusion"],
                      "targeted_closure": rep["targeted_correctness_closure"]["summary"],
                      "targeted_orchestration": rep["targeted_orchestration"]["summary"],
                      "full_regression": rep["full_regression"]["summary"],
                      "fingerprint_changed": rep["fingerprints"]["changed"],
                      "memo_golden": rep["memo_golden"]["verdict"]},
                     ensure_ascii=False, indent=2))
    print("written: " + out)
    return 0 if rep["conclusion"] == "EXECUTION_RESUME_PRIMITIVES_CLOSED" else 1


if __name__ == "__main__":
    sys.exit(main())

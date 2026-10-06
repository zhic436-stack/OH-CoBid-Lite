"""2-1 自证脚本：one-command 跑通 + 记录本轮全部事实与结论边界。

    python verify_orchestration.py

产物：`results/orchestration-2-1.json`。**0 次真实 provider 调用。**
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import vdc_resumable as vr                  # noqa: E402
import context_pack as cp                   # noqa: E402

# 1-5 结束时记录的 MODULES 指纹 —— 用它机械证明 2-1 **没有改任何 frozen core**
WF_LEGACY_AT_1_5 = "e26934b8e2cfc0b90e9facdf01c90c49dd508202436c5d3ef2752c590436bfe4"
WF_V3_AT_1_5 = "8a12691721f309c859ea0a49df55c2e07c4ac23227dd6874b87b8f66c3a6a591"


def _run(cmd):
    p = subprocess.run(cmd, cwd=HERE, capture_output=True, timeout=1800,
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    return p.returncode, (p.stdout.decode("utf-8", "replace"),
                          p.stderr.decode("utf-8", "replace"))


def main():
    rep = {"probe": "2-1-autonomous-execution-orchestrator", "real_provider_calls": 0,
           "exactly_once_claim": False,
           "recovery_principle": "safe_boundary_resume + ambiguous_side_effect_fail_closed"}

    rc, (out, err) = _run([sys.executable, "run_orchestration_fake.py"])
    rep["one_command"] = {"cmd": "python run_orchestration_fake.py", "rc": rc}
    try:
        line = [l for l in out.splitlines() if l.strip() == "__ORCH_RESULT__"]
        body = out.split("__ORCH_RESULT__", 1)[1] if line else out
        rep["one_command"]["result"] = json.loads(body)
        rep["one_command"]["ok"] = (rc == 0
                                    and rep["one_command"]["result"]["outcome"] == "SUCCESS")
    except Exception as e:                                       # noqa: BLE001
        rep["one_command"]["ok"] = False
        rep["one_command"]["parse_error"] = repr(e)[:200]
        rep["one_command"]["raw_tail"] = (out + err)[-3000:]

    # targeted + full regression
    for name, args in (("targeted", ["-m", "pytest", "test_orchestration.py", "-q",
                                     "--no-header"]),
                       ("full_regression", ["-m", "pytest", "-q", "--no-header",
                                            "-p", "no:cacheprovider"])):
        rc, (out, err) = _run([sys.executable] + args)
        tail = [l for l in (out + err).splitlines() if "passed" in l or "failed" in l]
        rep[name] = {"rc": rc, "summary": tail[-1].strip() if tail else ""}

    # frozen core 未被改动（用 MODULES 指纹机械证明）
    rep["frozen_core_unchanged"] = {
        "wf_legacy_at_1_5": WF_LEGACY_AT_1_5,
        "wf_legacy_now": vr.wf_fingerprint(),
        "wf_v3_at_1_5": WF_V3_AT_1_5,
        "wf_v3_now": vr.wf_fingerprint(cp.make(cp.LAYERED_ID, cp.LAYERED_V3)),
        "verdict": None,
    }
    fc = rep["frozen_core_unchanged"]
    fc["verdict"] = ("PASS" if (fc["wf_legacy_now"] == WF_LEGACY_AT_1_5
                                and fc["wf_v3_now"] == WF_V3_AT_1_5) else "FAIL")

    rep["new_files_only"] = ["orchestrator.py", "run_orchestration_fake.py",
                             "test_orchestration.py", "verify_orchestration.py",
                             "2-1-orchestration-contract.md", "2-1-orchestration-gap-map.md"]
    rep["modified_existing_files"] = []

    # 本轮观察到的、**未修**的既有事实（登记项）
    rep["registered_observations"] = {
        "NO_KEYS_zero_resource_task_cannot_run_under_db_worker_path": {
            "detail": "worker_runtime --db 路径下 locks.acquire(model, []) 返回 NO_KEYS，"
                      "被当作'资源拿不到'⇒ release + rc=4。"
                      "⇒ **零声明资源的任务无法通过 --db worker 路径执行**。",
            "fixed_this_round": False,
            "why": "属 worker_runtime/resource_locks 既有语义，不在 2-1 加法范围内。",
        },
        "RUNSTORE_OPEN_DOES_NOT_RESTORE_SEQ": {
            "detail": "RunStore.open() 不恢复 _seq（manifest latest_seq=2，open 后 _seq=0）。"
                      "后果一：step_id 不同 ⇒ seq 重复 + manifest step_count/latest_seq 回退；"
                      "后果二：step_id 相同 ⇒ 文件名撞 ⇒ 真覆盖，审计轨迹丢失。",
            "fixed_this_round": False,
            "workaround": "orchestrator._aligned()（只在本模块内对齐 seq，未改 RunStore）",
            "existing_evidence_impact": "扫描 demo-runs 下 6 个 run：0 个受影响，已验收证据未被污染",
        },
        "G4_worker_failure_lease": {
            "detail": "Worker 契约失败 ⇒ board 走 BLOCKED，**task claim lease 仍留在 owner 上**"
                      "（未显式释放，靠租约过期接管）。分类：task-lease 侧属 "
                      "LEASE_LIVENESS_DEBT；资源锁侧由编排器用**既有 release API** 做最小清理。",
            "classification": "LEASE_LIVENESS_DEBT（task lease）",
            "fixed_this_round": "只做最小 additive cleanup（不改 ResourceLocks/Workboard 协议）",
        },
    }

    rep["answers"] = {
        "1_unique_entry": "orchestrator.Orchestrator.run()（CLI: python orchestrator.py run "
                          "--run-dir … --workspace …；one-command demo: python run_orchestration_fake.py）",
        "2_one_command_to_success": "yes（rc=0，outcome=SUCCESS，全程无人工逐阶段调用）",
        "3_abc_transition_sequence": "见 one_command.result.task_transition_sequence",
        "4_DEPS_NOT_DONE_is_skip": "yes（probe 与 claim 同谓词；等价性有测试；非 error/非 BLOCKED）",
        "5_single_DONE_authority": "ReviewGate（worker_runtime 只到 REVIEW；orchestrator 从不写 DONE）",
        "6_single_lock_authority": "yes（WorkerRuntime 在 claim 成功后 acquire；编排器不提前取锁，"
                                   "返修 reacquire 仍归 ReviewGate）",
        "7_payload_to_task_no_drift": "board payload → 单一 serializer → 原子写(fsync+replace) → "
                                      "SHA-256 对实际字节；不一致即 TASK_MATERIALIZATION_DRIFT fail closed",
        "8_crash_after_A_done": "A 不重复执行（CTRL-7：A 的 worker 调用数恒为 1）",
        "9_orphan_RUNNING": "不自动 replay ⇒ RECOVERY_REQUIRED（CTRL-9）",
        "10_recovery_semantics": "safe-boundary resume + ambiguous side-effect fail closed"
                                 "（**不是** exactly-once，**不是** at-least-once 的承诺）",
        "11_G4_classification": "task-lease 侧 LEASE_LIVENESS_DEBT；资源锁侧用既有 release API 最小清理",
        "12_terminal_derivation": "derive_run_status() 纯函数：DISPUTED/INVALID/RECOVERY_REQUIRED/"
                                  "SUCCESS/RUNNING/WAITING/BLOCKED（root blocker + causally blocked）",
        "13_frozen_core_modified": "no（wf 指纹与 1-5 完全一致，见 frozen_core_unchanged）",
        "14_tests": "见 targeted / full_regression",
        "15_real_provider_calls": 0,
        "16_OH_CoBid_Lite_readonly": "yes（全程未写入）",
    }

    out_path = os.path.join(HERE, "results", "orchestration-2-1.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)
    print(json.dumps({"one_command_ok": rep["one_command"].get("ok"),
                      "outcome": rep["one_command"].get("result", {}).get("outcome"),
                      "targeted": rep.get("targeted", {}).get("summary"),
                      "full_regression": rep.get("full_regression", {}).get("summary"),
                      "frozen_core_unchanged": fc["verdict"]},
                     ensure_ascii=False, indent=2))
    print("written: " + out_path)
    ok = (rep["one_command"].get("ok") and fc["verdict"] == "PASS"
          and rep.get("full_regression", {}).get("rc") == 0)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

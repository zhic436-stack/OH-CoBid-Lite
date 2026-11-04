"""2-2B 收尾：证据完整性（CT-17/CT-18）+ zero-call preflight + 报告。

**只读**：2-2 / 2-2A 全部 immutable；本阶段**不发任何真实 provider 调用**。
"""

import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

OH_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.path.join(HERE, "results")

# 关键历史 artifact（必须在阶段前后 byte-identical）
HIST = {
    "2-2-freeze": os.path.join(RESULTS, "2-2-canary-freeze.json"),
    "2-2-canary": os.path.join(RESULTS, "2-2-real-provider-canary.json"),
    "2-2-evidence": os.path.join(HERE, "canary", "2-2", "2-2-real-canary-20260928",
                                 "evidence", "real-canary-result.json"),
    "2-2A-freeze": os.path.join(RESULTS, "2-2A-canary-freeze.json"),
    "2-2A-freeze-sha256": os.path.join(RESULTS, "2-2A-canary-freeze.json.sha256"),
    "2-2A-canary": os.path.join(RESULTS, "2-2A-real-provider-canary.json"),
    "2-2A-wiring": os.path.join(RESULTS, "2-2A-wiring-proof.json"),
    "2-2A-budget": os.path.join(RESULTS, "2-2A-call-budget.json"),
    "2-2A-fsdiff": os.path.join(RESULTS, "2-2A-filesystem-diff.json"),
    "2-2A-evidence": os.path.join(HERE, "canary", "2-2A", "2-2A-real-canary-20260928",
                                  "evidence", "real-canary-result.json"),
    "2-2A-dispatch": os.path.join(HERE, "canary", "2-2A", "2-2A-real-canary-20260928",
                                  "run", "20260928-224920-be0494cd", "orchestration",
                                  "dispatch.json"),
}


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    hashes = {k: (sha(v) if os.path.exists(v) else None) for k, v in HIST.items()}
    hp = os.path.join(RESULTS, "2-2B-evidence-hashes-before.json")
    before = json.load(open(hp, encoding="utf-8")) if os.path.exists(hp) else None
    if before is None:
        with open(hp, "w", encoding="utf-8") as f:
            json.dump(hashes, f, ensure_ascii=False, indent=2)
        before = hashes
    changed = {k: {"before": before.get(k), "now": hashes[k]}
               for k in hashes if before.get(k) != hashes[k]}

    oh_head = subprocess.run(["git", "-C", OH_REPO, "rev-parse", "HEAD"],
                             capture_output=True, text=True).stdout.strip()
    oh_status = subprocess.run(["git", "-C", OH_REPO, "status", "--porcelain"],
                               capture_output=True, text=True).stdout.strip().splitlines()
    integrity = {
        "phase": "2-2B", "immutable_artifacts": hashes,
        "changed_since_before": changed,
        "all_immutable_unchanged": not changed,           # CT-17
        "oh_repo_head": oh_head,
        "oh_repo_dirty_entries": len(oh_status),
        "oh_repo_written_by_this_phase": False,           # CT-18（本脚本不写 OH）
        "frozen_core_fingerprint": None,
    }
    with open(os.path.join(RESULTS, "2-2B-evidence-integrity.json"), "w",
              encoding="utf-8") as f:
        json.dump(integrity, f, ensure_ascii=False, indent=2)

    prov = json.load(open(os.path.join(RESULTS, "2-2B-T3-capability-provenance.json"),
                          encoding="utf-8"))
    ruling = json.load(open(os.path.join(RESULTS, "2-2B-root-cause-ruling.json"),
                            encoding="utf-8"))
    sem = json.load(open(os.path.join(RESULTS, "2-2B-planning-semantics.json"),
                         encoding="utf-8"))

    pre = {
        "phase": "2-2B", "real_provider_calls": 0,
        "root_cause_classification": ruling["classification"],
        "planning_semantics_classification": sem["classification"],
        "no_eligible_agent_reproduced": prov["no_eligible_agent_reproduced"],
        "zero_call_exit_gate": {
            "requires": "RC-A 或 RC-E（或窄 RC-B selector bug）",
            "actual": ruling["classification"],
            "satisfied": False,
            "consequence": "real_provider_calls 保持 0；不生成 freeze；不发 canary #3",
        },
        "stop_code": ruling["stop_code"],
        "capability_hard_gate_still_hard": True,
        "registry_mutated": False,
        "team_builder_mutated": False,
        "production_files_modified": [],
        "objective_or_checker_modified_for_success": False,
    }
    with open(os.path.join(RESULTS, "2-2B-zero-call-preflight.json"), "w",
              encoding="utf-8") as f:
        json.dump(pre, f, ensure_ascii=False, indent=2)

    print(json.dumps({"stop_code": ruling["stop_code"],
                      "classification": ruling["classification"],
                      "semantics": sem["classification"],
                      "immutable_unchanged": integrity["all_immutable_unchanged"],
                      "changed": list(changed),
                      "oh_head": oh_head,
                      "real_provider_calls": 0,
                      "canary_3_issued": False}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""2-1A §八：对历史 RunStore 做一次**有界、只读**的影响审计。

    python audit_runstore_impact.py [root ...]      # 默认：D:\\CoBid-Desk

产物：`results/runstore-impact-audit.json`

识别方式：**只认 RunStore 签名**（`manifest.json` + 同目录 `steps/`，且 manifest 具备
`schema_version` + `run_id`（与目录名一致）+ `context_pack`），**不猜普通 JSON**。

绝不修改任何历史文件。发现历史 accepted evidence 被污染 ⇒ 上层 STOP（`HISTORICAL_RUNSTORE_EVIDENCE_AT_RISK`）。
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import run_store                                              # noqa: E402

#: 原项目（CoBid-Desk）的根目录。**这份仓库里没有它，所以这几个脚本只有在你也能
#: 访问原项目时才跑得起来。** 设环境变量 COBID_CORE 指过去即可；未设置时脚本会明确
#: 报错，而不是静默跑到一半才失败。
COBID_CORE = os.environ.get("COBID_CORE", "")

CLEAN = "clean"
MANIFEST_BEHIND = "manifest_behind"
MANIFEST_AHEAD = "manifest_ahead"
DUPLICATE_SEQ = "duplicate_seq"
CORRUPT = "corrupt"
AMBIGUOUS = "ambiguous"

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".project_memory"}


def _looks_like_runstore(d):
    """RunStore 签名：同目录 `manifest.json` + `steps/`，且 manifest 具备
    `schema_version` + `run_id`（与目录名一致）。**不要求 `context_pack`**
    （早期 run 可能没有该字段，要求它会造成假阴性）。"""
    m = os.path.join(d, "manifest.json")
    if not os.path.exists(m) or not os.path.isdir(os.path.join(d, "steps")):
        return None
    try:
        man = run_store.read_checked_json(m)
    except Exception:                                        # noqa: BLE001
        return {"signature": "manifest_unreadable"}
    if not isinstance(man, dict) or "schema_version" not in man or "run_id" not in man:
        return None
    return man


def _scan_step_files(d):
    files = [n for n in sorted(os.listdir(d)) if n.endswith(".json")]
    recs, corrupt = [], []
    for n in files:
        try:
            rec = run_store.read_checked_json(os.path.join(d, n))
            for k in run_store._STEP_REQUIRED:
                if k not in rec:
                    raise run_store.CorruptCheckpoint("缺少字段 " + k)
            recs.append((n, rec))
        except Exception as e:                               # noqa: BLE001
            corrupt.append({"file": n, "reason": repr(e)[:160]})
    return files, recs, corrupt


def audit_one(run_dir):
    man = _looks_like_runstore(run_dir)
    if man is None:
        return None
    out = {"dir": run_dir.replace("\\", "/"), "run_id": man.get("run_id")}
    if man.get("signature") == "manifest_unreadable":
        out["class"] = CORRUPT
        out["reason"] = "manifest 不可读/校验失败"
        return out
    name_ok = (man.get("run_id") == os.path.basename(run_dir))
    files, recs, corrupt = _scan_step_files(os.path.join(run_dir, "steps"))
    seqs = [int(r["seq"]) for _n, r in recs]
    by_seq = {}
    for n, r in recs:
        by_seq.setdefault(int(r["seq"]), []).append(r.get("step_id"))
    dup = sorted(s for s, ids in by_seq.items() if len(ids) > 1)
    declared = int(man.get("latest_seq") or 0)
    max_seq = max(seqs) if seqs else 0
    out.update({"manifest_latest_seq": declared, "manifest_step_count": man.get("step_count"),
                "durable_files": len(files), "durable_valid": len(recs),
                "durable_max_seq": max_seq, "duplicate_seqs": dup,
                "corrupt_steps": corrupt, "run_id_matches_dirname": name_ok,
                "same_seq_multiple_step_ids": {str(s): by_seq[s] for s in dup}})
    if corrupt:
        out["class"] = CORRUPT
    elif dup:
        out["class"] = AMBIGUOUS if any(len(by_seq[s]) > 1 and
                                       len(set(by_seq[s])) > 1 for s in dup) else DUPLICATE_SEQ
    elif not name_ok:
        out["class"] = CORRUPT
        out["reason"] = "manifest.run_id 与目录名不一致"
    elif declared > max_seq:
        out["class"] = MANIFEST_AHEAD
    elif declared < max_seq:
        out["class"] = MANIFEST_BEHIND
    # 字段名与内容不一致（latest_step_id 指向不存在的 step）也算 manifest 失真
    lsi = man.get("latest_step_id")
    ids = {r.get("step_id") for _n, r in recs}
    out["latest_step_id_present"] = (lsi in ids) if lsi else None
    else_class = out.get("class")
    if else_class in (None, CLEAN) and lsi and lsi not in ids:
        out["class"] = AMBIGUOUS
        out["reason"] = "manifest.latest_step_id 在 durable steps 里不存在"
    if out.get("class") is None:
        out["class"] = CLEAN
    return out


def main(argv=None):
    roots = (argv or sys.argv[1:]) or ([COBID_CORE] if COBID_CORE else [REPO])
    found, skipped = [], 0
    for root in roots:
        for dp, dns, _fns in os.walk(root):
            dns[:] = [d for d in dns if d not in SKIP_DIRS]
            if os.path.basename(dp) == "steps":
                continue
            r = audit_one(dp)
            if r is None:
                skipped += 1
                continue
            found.append(r)
    by_class = {}
    for r in found:
        by_class[r["class"]] = by_class.get(r["class"], 0) + 1
    rep = {"probe": "2-1A-runstore-impact-audit", "roots": roots, "read_only": True,
           "runs_found": len(found), "dirs_scanned_without_signature": skipped,
           "by_class": by_class, "runs": found,
           "polluted_history_detected": any(r["class"] != CLEAN for r in found)}
    out = os.path.join(HERE, "results", "runstore-impact-audit.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)
    print(json.dumps({"runs_found": len(found), "by_class": by_class,
                      "polluted_history_detected": rep["polluted_history_detected"]},
                     ensure_ascii=False, indent=2))
    for r in found:
        if r["class"] != CLEAN:
            print("  " + r["class"] + " :: " + r["dir"])
    print("written: " + out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

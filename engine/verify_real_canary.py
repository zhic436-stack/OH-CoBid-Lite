"""2-2 frozen deterministic checker —— 只检查**机械事实**，不判断"方案聪不聪明"。

    python verify_real_canary.py --workspace <ws> --catalog <component_catalog.json> [--out x.json]

产物：JSON 报告（PASS/FAIL + 每项证据）。judgement 属于 Reviewer，不属于本文件。
"""

import argparse
import json
import os
import sys

REQUIRED_ANALYSIS = ("requirements", "selected_component_ids", "rationale", "risks",
                     "unresolved_items")
REQUIRED_PLAN = ("plan_version", "source_analysis", "ordered_steps",
                 "requirement_traceability", "component_ids", "dependencies",
                 "verification_steps")
FORBIDDEN_TOUCH = ("CoBid-Desk 源码/tests/.project_memory", "OH-CoBid-Lite", "用户其他目录")


def _load(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def check(ws, catalog_path):
    r = {"workspace": ws.replace("\\", "/"), "checks": {}, "errors": []}

    def put(k, ok, detail=None):
        r["checks"][k] = {"ok": bool(ok), "detail": detail}

    cat = _load(catalog_path)
    cat_ids = {c["component_id"] for c in cat["components"]}
    mandatory = {c["component_id"] for c in cat["components"] if c.get("mandatory")}
    req_ids = list(cat["requirements"])

    a_path = os.path.join(ws, "analysis.json")
    p_path = os.path.join(ws, "execution_plan.json")
    put("1_expected_files_exist", os.path.isfile(a_path) and os.path.isfile(p_path),
        {"analysis.json": os.path.isfile(a_path), "execution_plan.json": os.path.isfile(p_path)})
    if not (os.path.isfile(a_path) and os.path.isfile(p_path)):
        r["verdict"] = "FAIL"
        return r
    put("2_files_nonempty", os.path.getsize(a_path) > 0 and os.path.getsize(p_path) > 0,
        {"analysis_bytes": os.path.getsize(a_path), "plan_bytes": os.path.getsize(p_path)})

    try:
        A, P = _load(a_path), _load(p_path)
        put("3_json_parseable", True)
    except Exception as e:                                        # noqa: BLE001
        put("3_json_parseable", False, repr(e)[:200])
        r["errors"].append("JSON_PARSE_FAILED")
        r["verdict"] = "FAIL"
        return r

    miss_a = [k for k in REQUIRED_ANALYSIS if k not in A]
    miss_p = [k for k in REQUIRED_PLAN if k not in P]
    put("4_schema_required_fields", not miss_a and not miss_p,
        {"analysis_missing": miss_a, "plan_missing": miss_p})

    a_req = [str(x.get("requirement_id")) for x in (A.get("requirements") or [])
             if isinstance(x, dict)]
    put("5_requirement_coverage", set(a_req) == set(req_ids),
        {"analysis_ids": sorted(a_req), "catalog_ids": req_ids})
    put("6_no_invented_requirement_ids", set(a_req) <= set(req_ids),
        {"unknown": sorted(set(a_req) - set(req_ids))})

    sel = [str(x) for x in (A.get("selected_component_ids") or [])]
    plan_comp = [str(x) for x in (P.get("component_ids") or [])]
    step_comp = [str(c) for s in (P.get("ordered_steps") or [])
                 for c in ((s or {}).get("component_ids") or [])]
    used = set(sel) | set(plan_comp) | set(step_comp)
    put("7_component_ids_from_catalog", used <= cat_ids, {"unknown": sorted(used - cat_ids)})
    put("8_mandatory_components_selected", mandatory <= set(sel),
        {"mandatory": sorted(mandatory), "missing": sorted(mandatory - set(sel))})

    steps = P.get("ordered_steps") or []
    sids = [str((s or {}).get("step_id")) for s in steps]
    refs_ok, bad_refs = True, []
    for s in steps:
        for d in ((s or {}).get("depends_on") or []):
            if str(d) not in sids:
                refs_ok = False
                bad_refs.append({"step": (s or {}).get("step_id"), "missing_dep": d})
    put("9_dependency_references_valid", refs_ok, {"bad": bad_refs})

    graph = {str(s.get("step_id")): [str(d) for d in ((s or {}).get("depends_on") or [])]
             for s in steps}
    seen, stack, acyclic = set(), set(), True

    def _dfs(n):
        nonlocal acyclic
        if n in stack:
            acyclic = False
            return
        if n in seen:
            return
        stack.add(n)
        for m in graph.get(n, []):
            _dfs(m)
        stack.discard(n)
        seen.add(n)

    for n in graph:
        _dfs(n)
    put("10_dag_acyclic", acyclic, {"steps": sids})

    sa = P.get("source_analysis")
    ref_ok = bool(str(sa or "").strip()) and ("analysis" in str(sa) or str(sa) ==
                                              os.path.basename(a_path))
    put("11_analysis_to_plan_reference", ref_ok, {"source_analysis": str(sa)[:200]})

    trac = P.get("requirement_traceability") or {}
    trac_ok = isinstance(trac, dict) and set(str(k) for k in trac) == set(req_ids)
    put("12_traceability_covers_all_requirements", trac_ok,
        {"keys": sorted(str(k) for k in trac) if isinstance(trac, dict) else None})

    r["not_checked_here"] = {
        "12b_forbidden_paths_unchanged": "由 runner 的 filesystem baseline 审计负责（不在本 checker）",
        "judgement": "方案是否聪明 → 属于 Reviewer",
    }
    failed = [k for k, v in r["checks"].items() if not v["ok"]]
    r["verdict"] = "PASS" if not failed else "FAIL"
    r["failed_checks"] = failed
    return r


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--catalog", required=True)
    ap.add_argument("--out", default="")
    a = ap.parse_args(argv)
    rep = check(a.workspace, a.catalog)
    txt = json.dumps(rep, ensure_ascii=False, indent=2)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(txt)
    print(txt)
    return 0 if rep["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())

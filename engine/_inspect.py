import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
print("STATE", d["state"], "| GRADE", d["verification_grade"], "| exec_allowed", d["execution_allowed"])
print("NOTE", d.get("verification_note"))
print("CALLS", d["cost"]["calls"], "tokens", d["cost"]["tokens_in"], "/", d["cost"]["tokens_out"])
print("per_agent", json.dumps(d["cost"]["per_agent"], ensure_ascii=False))
print("counts total/res/rej =", d["objections_total"], d["objections_resolved"], d["objections_rejected"])
for o in d["ledger"]:
    print("---", o.get("objection_id"), o.get("severity"), "->", o.get("status"),
          "| repair_round", o.get("repair_round"))
    print("  claim      :", str(o.get("claim"))[:220].replace("\n", " / "))
    print("  affected   :", str(o.get("affected_part"))[:160])
    print("  ev_proposed:", json.dumps(o.get("evidence_proposed") or o.get("evidence"), ensure_ascii=False)[:200])
    print("  eligible   :", o.get("evidence_eligible"))
    er = o.get("evidence_result") or {}
    print("  ev_result  : kind=%s executed=%s passed=%s" % (er.get("kind"), er.get("executed"), er.get("passed")))
    print("  ev_output  :", str(er.get("output"))[:200].replace("\n", " / "))
    for v in (o.get("verdicts") or []):
        print("  verdict    :", v.get("by"), v.get("verdict"), "|", str(v.get("reason"))[:180])

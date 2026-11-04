import os
import json, os, re, glob, statistics as st
# 结果目录 = 仓库根 / results。**不要写死绝对路径** —— 别人 clone 到别的盘就失效。
ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results")
ARMS = ["G0_single","G1_independent","G2_debate","G3_ohcobid_full","G3_ohcobid_no_cross_check","G3_ohcobid_no_calibration"]
def load(d):
    rows=[]
    for p in glob.glob(os.path.join(d,"e2e_tasks","*.json")):
        try: j=json.load(open(p,encoding="utf-8"))
        except Exception: continue
        m=j.get("metrics") or {}
        arm=j.get("method") or j.get("arm") or os.path.basename(p).split("_seed")[0]
        rows.append({"file":os.path.basename(p),"arm":arm,"m":m})
    return rows
dirs={0:(os.path.join(ROOT,"ablation-2x2-seed0-expon"),None),}
# 6 个目录：seed0/1/2 × expon/expoff
all_rows={}
for s in (0,1,2):
    for mode in ("expon","expoff"):
        d=os.path.join(ROOT,f"ablation-2x2-seed{s}-{mode}")
        if os.path.isdir(d): all_rows[(s,mode)]=load(d)
print("seed/mode 目录装载:", {k:len(v) for k,v in all_rows.items()})
def undetected(m):
    return 1 if (m.get("correct") is False and not m.get("error_detected")) else 0
def per_seed(mode):
    out={}
    for s in (0,1,2):
        rows=all_rows.get((s,mode)) or []
        by={}
        for r in rows: by.setdefault(r["arm"],[]).append(r)
        for arm,rs in by.items():
            ue=[undetected(r["m"]) for r in rs]
            tk=[r["m"].get("total_tokens") for r in rs if isinstance(r["m"].get("total_tokens"),(int,float))]
            cl=[r["m"].get("llm_calls") for r in rs if isinstance(r["m"].get("llm_calls"),(int,float))]
            out.setdefault(arm,{})[s]={"n":len(rs),"undetected":(sum(ue)/len(ue) if ue else None),
                                       "tokens":(sum(tk)/len(tk) if tk else None),
                                       "calls":(sum(cl)/len(cl) if cl else None)}
    return out
for mode in ("expon","expoff"):
    print(f"\n===== mode={mode} =====")
    ps=per_seed(mode)
    print(f"{'arm':32s} {'n/seed':>7s} {'漏检 seed0/1/2':>20s} {'跨seed一致':>10s} {'tokens(均)':>11s} {'calls(均)':>9s}")
    for arm in ARMS:
        if arm not in ps: continue
        us=[ps[arm].get(s,{}).get("undetected") for s in (0,1,2)]
        if all(u is None for u in us): continue
        ns=set(ps[arm].get(s,{}).get("n") for s in (0,1,2))
        same = "是" if (len(set([round(u,4) if u is not None else None for u in us]))==1) else "否"
        tk=[ps[arm].get(s,{}).get("tokens") for s in (0,1,2) if ps[arm].get(s,{}).get("tokens") is not None]
        cl=[ps[arm].get(s,{}).get("calls") for s in (0,1,2) if ps[arm].get(s,{}).get("calls") is not None]
        print(f"{arm:32s} {str(sorted(ns)):>7s} {str(['%.4f'%u if u is not None else '-' for u in us]):>20s} {same:>10s} {(('%.1f'%st.mean(tk)) if tk else '-'):>11s} {(('%.2f'%st.mean(cl)) if cl else '-'):>9s}")

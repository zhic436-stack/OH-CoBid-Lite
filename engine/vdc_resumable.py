"""可中断、可恢复的 VDC 运行（P0 —— 把 vdc_run 接到 run_store 上）。

用法：
  python vdc_resumable.py run    --task-file task_bug.txt --level 1
  python vdc_resumable.py run    --task-file task_bug.txt --level 1 --crash-after-step 2
  python vdc_resumable.py resume --run-id <id> --task-file task_bug.txt --level 1
  python vdc_resumable.py status --run-id <id>

三件事：
  checkpoint = 状态转换（team_built / planner_done / critics_done / evidence_done / repair_done / lock）
  调用台账   = 每一次模型调用（幂等键 = step + agent + model + family + messages）
  恢复语义   = 确定性重放 + 台账备忘：程序重跑一遍，所有【已经成功过】的模型调用
               从台账里读回来，不再向 provider 发第二次请求、不再付第二次钱。
"""

import argparse
import hashlib
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import context_pack as context_pack_mod
import gateway
import run_store
import vdc_lite
import vdc_run

ROOT = os.path.dirname(os.path.abspath(__file__))
RUNS_ROOT = os.path.join(ROOT, "runs")
MODULES = ["gateway.py", "registry.py", "team_builder.py", "vdc_lite.py",
           "vdc_run.py", "run_store.py", "vdc_resumable.py",
           # 0-2：pack 实现也进指纹 —— 否则改 pack 实现不会让指纹失效（静默漏洞）
           "context_pack.py",
           # 1-1：layered-context@2 的实现体，同理必须进指纹
           "context_manager.py",
           # L3：layered-context@3 的实现体（State Segment 纯函数层），同理必须进指纹
           "epoch_state.py"]


def wf_fingerprint(context_pack=None):
    """resume 指纹 = 代码内容 + schema + **run 自己的 pack 版本**。

    这里的 pack 必须是 run 声明的那个，不能用"当前默认"算 —— 否则老 run 永远对不上。
    不传时按 **legacy** 处理：今天所有 run 都是 legacy，零参调用必须等于"当前代码的指纹"。
    """
    if context_pack is None:
        context_pack = context_pack_mod.legacy()
    return run_store.workflow_fingerprint([os.path.join(ROOT, m) for m in MODULES],
                                          context_pack=context_pack)


def _peek_pack(runs_root, run_id):
    """resume 之前先看 manifest 记录的 pack（指纹必须用它来算）。

    缺字段 ⇒ historical legacy@1（不是当前默认 pack）。
    """
    if not run_id:
        return context_pack_mod.legacy(), False
    p = os.path.join(runs_root, run_id, "manifest.json")
    if not os.path.exists(p):
        return context_pack_mod.legacy(), False
    return context_pack_mod.normalize_decl(run_store.read_checked_json(p))


def _sha(text):
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _counts(ledger):
    c = {}
    for o in ledger or []:
        c[o.get("status")] = c.get(o.get("status"), 0) + 1
    return c


class ResumableRun:
    def __init__(self, task, forced_level=None, run_id=None, runs_root=RUNS_ROOT,
                 crash_after_step=None, crash_after_call=None,
                 allow_fingerprint_change=False, log=print):
        self.task = task
        self.forced_level = forced_level
        self.log = log
        self.runs_root = runs_root
        self.crash_after_step = crash_after_step
        self.crash_after_call = crash_after_call
        # pack 必须在算指纹【之前】确定：指纹包含 pack 版本
        self.pack, self.pack_inferred = _peek_pack(runs_root, run_id)
        self.wf = wf_fingerprint(self.pack)
        self.replayed = 0
        self.called = 0
        self.steps = 0        # 本进程提交的 checkpoint 数
        self.seq = 0          # 本次重放走到第几刀（与已提交的 seq 对齐）
        self.skipped = 0      # 重放时跳过（因为崩溃前已提交）的刀数
        self.resume_seq = 0
        self.existing = {}
        self.phase = "bootstrap"
        self.resume_info = None
        self.state = {"phase": "bootstrap", "ledger": [], "objections_total": 0,
                      "objection_states": {}, "lock": None, "verification_grade": None,
                      "execution_allowed": None}
        if run_id:
            self.store = run_store.RunStore.open(
                runs_root, run_id, wf_fingerprint=self.wf,
                allow_fingerprint_change=allow_fingerprint_change)
            # 以 manifest 为准（RunStore.open 里已经过 pack 门：找不到实现会直接抛）
            self.pack = self.store.context_pack
            self.pack_inferred = self.store.context_pack_inferred
            self.log("[pack] " + context_pack_mod.component(self.pack)
                     + "  memo_scheme=" + str(context_pack_mod.memo_scheme(self.pack))
                     + ("  (由缺失字段推断为 historical legacy)" if self.pack_inferred else ""))
            self.resume_info = self.store.resume()
            self.resume_seq = self.resume_info["resume_from_seq"]
            self.store._seq = self.resume_seq
            self.existing = {s["seq"]: s for s in self.store.valid_steps()}
            self.log("[resume] run_id=" + run_id
                     + "  最后一个完整 checkpoint = " + str(self.resume_info["resume_from_step"])
                     + " (seq " + str(self.resume_info["resume_from_seq"]) + ")"
                     + ("  跳过坏 checkpoint " + str(len(self.resume_info["corrupt"]))
                        if self.resume_info["corrupt"] else ""))
        else:
            # 新 run：显式写入 legacy pack（不是"缺字段"，缺字段只属于历史 run）
            self.store = run_store.RunStore(runs_root, wf_fingerprint=self.wf,
                                            context_pack=self.pack)

    # ---- 猝死注入 ----
    def _die(self, why):
        self.log("")
        self.log("!!!! 模拟进程猝死（os._exit(9)：不做任何清理、不写任何收尾）")
        self.log("     " + why)
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(9)

    # ---- checkpoint ----
    def commit(self, step_id, state_after):
        before = self.state
        self.state = state_after
        self.seq += 1
        if self.seq <= self.resume_seq:
            # 这一刀在崩溃前已经提交过。重放时【不重写、不重复计数】，只校验重放与历史一致。
            prev = self.existing.get(self.seq)
            if prev is None or prev["step_id"] != step_id:
                raise run_store.RunStoreError(
                    "重放与已提交的 checkpoint 不一致：seq=" + str(self.seq)
                    + " 历史=" + str(prev and prev["step_id"]) + " 本次=" + step_id)
            self.skipped += 1
            return
        self.store._seq = self.seq - 1
        self.store.commit_step(step_id, before, state_after,
                               extra={"calls": self.called, "replayed": self.replayed})
        self.steps += 1
        self.log("   [checkpoint] seq=" + str(self.steps) + "  " + step_id
                 + "   已调用=" + str(self.called) + " 复用=" + str(self.replayed))
        if self.crash_after_step and self.steps >= self.crash_after_step:
            self._die("在第 " + str(self.steps) + " 个 checkpoint 落盘之后猝死")

    def on_event(self, kind, payload):
        self.phase = kind
        st = dict(self.state)
        if kind == "planner_done":
            scheme = payload.get("scheme") or ""
            st["scheme_chars"] = len(scheme)
            st["plan_sha256"] = _sha(scheme)
        elif kind in ("critics_done", "evidence_done", "repair_done"):
            led = payload.get("objections") or []
            st["ledger"] = led
            st["objections_total"] = len(led)
            st["objection_states"] = _counts(led)
            if kind == "repair_done":
                st["repair_round"] = payload.get("round")
        elif kind == "lock":
            led = payload.get("objections") or []
            if led:
                st["ledger"] = led
            st["lock"] = payload.get("state")
            st["verification_grade"] = payload.get("verification_grade")
            st["execution_allowed"] = payload.get("execution_allowed")
        self.commit(kind, st)

    # ---- 模型调用：台账命中即复用 ----
    def chat(self, agent, messages, temperature=0.3, **kw):
        step = self.phase
        # ④ 台账接入：scheme 2（@2/@3）的 key 必须带语义指纹 —— 用 call_identity
        #   一次算定 (sf, renderer_id)，key 与记录共用同一对值。
        sf, renderer_id = run_store.RunStore.call_identity(self.pack, (agent.get("model_id") or agent["model"]),
                                                           agent["family"])
        key = run_store.RunStore.call_key(step, agent["agent_id"], (agent.get("model_id") or agent["model"]),
                                          agent["family"], messages,
                                          context_pack=self.pack, semantics_fingerprint=sf)
        hit = self.store.lookup_call(key)
        if hit is not None:
            self.replayed += 1
            self.log("   [replay] " + step + " / " + agent["agent_id"]
                     + " 命中台账，未调用模型（0 token）")
            return hit["content"], (hit.get("usage") or {})
        entry = {"model_id": agent["agent_id"], "model": agent["model"],
                 "provider": agent.get("provider", "?"), "family": agent.get("family", "?"),
                 "base_url": agent["base"], "api_key": agent["key"],
                 "request_dialect": agent.get("request_dialect")}
        res = gateway.call(entry, messages, temperature=temperature,
                           max_tokens=kw.get("max_tokens", 8000), retries=2)
        if not res["ok"]:
            raise RuntimeError(res["error"]["kind"] + ": " + res["error"]["message"][:200])
        u = res["usage"]
        usage = {"prompt_tokens": u["input"], "completion_tokens": u["output"]}
        self.store.record_call(key, step, agent["agent_id"], agent["model"], agent["family"],
                               res["content"], request_id=res.get("request_id") or ("ck-" + key[:12]),
                               usage=usage, renderer_id=renderer_id, semantics_fingerprint=sf)
        self.called += 1
        if self.crash_after_call and self.called >= self.crash_after_call:
            self._die("在第 " + str(self.called) + " 次模型调用记账之后、本步 checkpoint 之前猝死")
        return res["content"], usage

    # ---- 主流程 ----
    def run(self):
        team, agents, cfg = vdc_run.prepare(self.task, forced_level=self.forced_level)
        if not team["ok"]:
            return {"state": "ABORTED", "reason": team["reason"], "team": team}
        team_brief = {"planner": team["planner"], "critics": team["critics"],
                      "critic_families": team["critic_families"],
                      "verifiers": team["verifiers"], "level": team["level"],
                      "heterogeneity_degraded": team["heterogeneity_degraded"]}
        self.state["team"] = team_brief
        if self.resume_info is None:
            self.store.start(meta={"level": team["level"], "team": team_brief,
                                   "task_sha256": _sha(self.task)})
        self.commit("team_built", self.state)

        res = vdc_lite.run_vdc(self.task, cfg, agents, chat_fn=self.chat,
                               log=self.log, on_event=self.on_event)
        res["run_id"] = self.store.run_id
        res["recovery"] = {"checkpoints": self.steps, "calls_this_process": self.called,
                           "calls_replayed_from_journal": self.replayed,
                           "resumed_from": (self.resume_info or {}).get("resume_from_step")}
        self.store.finish(status=run_store.DONE if not res.get("error") else run_store.FAILED,
                          extra={"state": res.get("state"),
                                 "verification_grade": res.get("verification_grade")})
        run_store.atomic_write_json(os.path.join(self.store.run_dir, "result.json"), res)
        return res


def main(argv=None):
    ap = argparse.ArgumentParser(description="可中断、可恢复的 VDC 运行（P0）")
    ap.add_argument("cmd", choices=["run", "resume", "status", "list"])
    ap.add_argument("--task-file", default="task_bug.txt")
    ap.add_argument("--level", type=int, default=1)
    ap.add_argument("--run-id", default="")
    ap.add_argument("--runs-root", default=RUNS_ROOT)
    ap.add_argument("--crash-after-step", type=int, default=0)
    ap.add_argument("--crash-after-call", type=int, default=0)
    ap.add_argument("--allow-fingerprint-change", action="store_true")
    args = ap.parse_args(argv)

    if args.cmd == "list":
        for r in run_store.list_runs(args.runs_root):
            s = run_store.RunStore(args.runs_root, run_id=r)
            s._manifest = s._load_manifest()
            print(json.dumps(s.summary(), ensure_ascii=False))
        return 0

    if args.cmd == "status":
        info = run_store.verify_run(args.runs_root, args.run_id)
        print(json.dumps({k: v for k, v in info.items() if k != "manifest"},
                         ensure_ascii=False, indent=2))
        return 0

    if os.environ.get("COBID_FAKE_MODELS") == "1":
        import fake_models
        fake_models.install()

    with open(args.task_file, "r", encoding="utf-8") as f:
        task = f.read().strip()

    r = ResumableRun(task, forced_level=args.level or None,
                     run_id=(args.run_id or None) if args.cmd == "resume" else None,
                     runs_root=args.runs_root,
                     crash_after_step=args.crash_after_step or None,
                     crash_after_call=args.crash_after_call or None,
                     allow_fingerprint_change=args.allow_fingerprint_change)
    try:
        res = r.run()
    except run_store.PersistError as e:
        print("")
        print("!! 持久化失败，已中止（绝不会假装成功）：" + str(e))
        return 3

    print("")
    print("=" * 70)
    if res.get("state") == "ABORTED":
        print("ABORTED: " + str(res.get("reason")))
    else:
        print("run_id=" + str(res.get("run_id"))
              + "  状态=" + str(res.get("state"))
              + "  证据等级=" + str(res.get("verification_grade"))
              + "  允许执行=" + str(res.get("execution_allowed")))
    print("本次进程：新增模型调用 " + str(r.called) + " 次；从台账复用 "
          + str(r.replayed) + " 次；checkpoint " + str(r.steps) + " 个")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    sys.exit(main())

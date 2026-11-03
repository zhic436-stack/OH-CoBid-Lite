"""把 vdc_lite 接到 registry + team_builder + gateway 上 —— 第一条真实闭环。

链路：用户任务 -> 规则式 task intake -> TeamBuilder -> Registry 选真实 AVAILABLE 且角色合格的模型
      -> Gateway 调用 -> Planner -> 异构 Critic 盲审 -> VDC 状态机 -> LOCK_RESOLVED / LOCK_DISPUTED
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gateway
import registry
import team_builder
import vdc_lite

ROOT = os.path.dirname(os.path.abspath(__file__))


def load_env():
    env = {}
    with open(os.path.join(ROOT, ".env"), "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def default_policy():
    return {"max_escalation": 1, "max_repair_rounds": 2,
            "allowed_kinds": ["command", "rule", "none"],
            "command_allow_prefix": ["python ", "python3 ", "pytest", "echo "],
            "command_denylist": ["rm ", "del ", "format", ">", ">>", "|", "&",
                                 "curl", "wget", "Invoke-", "Remove-", "shutdown", "rmdir"],
            "command_timeout_s": 30}


def make_chat(log=None):
    def _chat(agent, messages, temperature=0.3, **kw):
        entry = {"model_id": agent["agent_id"], "model": agent["model"],
                 "provider": agent.get("provider", "?"), "family": agent.get("family", "?"),
                 "base_url": agent["base"], "api_key": agent["key"],
                 "request_dialect": agent.get("request_dialect")}
        res = gateway.call(entry, messages, temperature=temperature,
                           max_tokens=kw.get("max_tokens", 8000), retries=2)
        if not res["ok"]:
            raise RuntimeError(res["error"]["kind"] + ": " + res["error"]["message"][:200])
        u = res["usage"]
        return res["content"], {"prompt_tokens": u["input"], "completion_tokens": u["output"]}
    return _chat


def build_agents(doc, env, team):
    """建 agents 表并标注每个模型在本轮里的岗位（participation）。"""
    agents = {}
    for m in doc["models"]:
        mid = m.get("model_id")
        e = registry.enrich(m, env)
        agents[mid] = {"agent_id": mid, "model": e["model"], "family": e["family"],
                       "provider": e.get("provider"), "base": e["base_url"],
                       "key": e["api_key"],
                       # 部署元数据（transport 方言：stream / thinking）必须随 agent 传递，
                       # 否则 VDC 全链路只能走非流长调用而被上游断连。
                       "request_dialect": dict(m.get("request_dialect") or {}),
                       "participation": {"planner": False, "critic": False, "verifier": False}}
    agents[team["planner"]]["participation"]["planner"] = True
    for mid in team["critics"]:
        agents[mid]["participation"]["critic"] = True
    for mid in team["verifiers"]:
        agents[mid]["participation"]["verifier"] = True
    return agents


def prepare(task, doc=None, env=None, policy=None, forced_level=None):
    """组队 + 建 agents 表 + 生成 cfg。返回 (team, agents, cfg)；组队失败时 agents/cfg 为 None。"""
    doc = doc if doc is not None else registry.load()
    env = env if env is not None else load_env()
    team = team_builder.build(doc, task, forced_level=forced_level)
    if not team["ok"]:
        return team, None, None
    agents = build_agents(doc, env, team)
    cfg = {"planner": team["planner"], "critics": team["critics"],
           "verifiers": team["verifiers"], "policy": policy or default_policy()}
    return team, agents, cfg


def run(task, doc=None, env=None, policy=None, log=print, forced_level=None, on_event=None):
    team, agents, cfg = prepare(task, doc=doc, env=env, policy=policy, forced_level=forced_level)
    if not team["ok"]:
        return {"state": "ABORTED", "reason": team["reason"], "team": team}

    res = vdc_lite.run_vdc(task, cfg, agents, chat_fn=make_chat(log), log=log, on_event=on_event)
    res["team"] = team
    res["participation"] = {k: v["participation"] for k, v in agents.items()}
    return res


def main():
    ap = argparse.ArgumentParser(description="VDC-Lite 真实闭环")
    ap.add_argument("--task-file", required=True)
    ap.add_argument("--level", type=int, default=0)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    with open(args.task_file, "r", encoding="utf-8") as f:
        task = f.read().strip()

    res = run(task, forced_level=args.level or None)

    print("");
    print("=" * 68)
    if res["state"] == "ABORTED":
        print("ABORTED: " + res["reason"]);
    else:
        print("状态=" + res["state"] + "  证据等级=" + res["verification_grade"]
              + "  允许执行=" + str(res["execution_allowed"]));
        print("调用 " + str(res["cost"]["calls"]) + " 次  tokens "
              + str(res["cost"]["tokens_in"]) + "/" + str(res["cost"]["tokens_out"]));
    print("组队: " + json.dumps(res.get("team", {}), ensure_ascii=False));
    print("=" * 68)
    if res.get("final_scheme"):
        print(res["final_scheme"][:2000])

    if args.out:
        with open(os.path.join(ROOT, args.out), "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
        print("");
        print("结果已写入 " + args.out)


if __name__ == "__main__":
    main()

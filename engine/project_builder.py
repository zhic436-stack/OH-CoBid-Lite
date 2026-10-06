"""Phase 4A — canonical project composition（production builder）。

把 canonical 控制链的**最小装配**提炼成生产可复用 builder，供 `project_runner.py` 与测试共用。

复用（**不复制任何 authority**）：
  registry.load / vdc_run.load_env / vdc_run.build_agents  →  canonical agent contract
  Orchestrator                                            →  workboard / resource locks /
                                                             WorkerRuntime / ReviewGate /
                                                             derive_run_status

**不实现**：不新造 claim / 不新造 terminal / 不绕过 ReviewGate。
`agents` 必须满足 canonical agent contract（agent_id/model/family/provider/base/key），
缺任一即 fail-closed —— 不允许 fixture 掩盖 production drift。
"""

import json
import os

AGENT_CONTRACT_FIELDS = ("agent_id", "model", "family", "provider", "base", "key")

DEFAULT_PLANNER = "deepseek-chat"
DEFAULT_WORKER = "deepseek-chat"
DEFAULT_REVIEWER = "gpt-5.5"


def canonical_team(*, planner=None, critics=None, verifiers=None):
    """canonical team 结构（与既有装配一致）。"""
    return {"planner": planner or DEFAULT_PLANNER,
            "critics": critics or [DEFAULT_REVIEWER],
            "verifiers": verifiers or [DEFAULT_WORKER],
            "level": 1,
            "heterogeneity_degraded": False}


def build_agents_or_raise(*, doc=None, env=None, team=None):
    """canonical agents map + fail-closed contract check。"""
    import registry
    import vdc_run
    doc = doc if doc is not None else registry.load()
    env = env if env is not None else vdc_run.load_env()
    team = team or canonical_team()
    agents = vdc_run.build_agents(doc, env, team)
    for mid, entry in agents.items():
        missing = [k for k in AGENT_CONTRACT_FIELDS if k not in entry]
        if missing:
            raise RuntimeError("canonical agent %s 缺 %s" % (mid, missing))
    return doc, env, team, agents


def build_project_orchestrator(*, run_dir, workspace, planner_chat_fn=None,
                               planner=None, worker_model=DEFAULT_WORKER,
                               reviewer_model=DEFAULT_REVIEWER, pack="legacy",
                               steps=6, doc=None, env=None, team=None):
    """装配 **canonical** Orchestrator（唯一 orchestration 入口）。"""
    import orchestrator as orch_mod
    doc, env, team, agents = build_agents_or_raise(doc=doc, env=env, team=team)
    planner_id = team["planner"] if planner is None else planner
    if planner_id not in agents:
        raise RuntimeError("planner %s 不在 canonical agents map" % planner_id)
    if worker_model not in agents:
        raise RuntimeError("worker %s 不在 canonical agents map" % worker_model)
    if reviewer_model not in agents:
        raise RuntimeError("reviewer %s 不在 canonical agents map" % reviewer_model)
    return orch_mod.Orchestrator(run_dir=run_dir, workspace=workspace, doc=doc,
                                 agents=agents, planner_id=planner_id,
                                 planner_chat_fn=planner_chat_fn,
                                 worker_model=worker_model,
                                 reviewer_model=reviewer_model,
                                 pack=pack, steps=steps)


def write_lock(run_dir, *, state="LOCK_RESOLVED", execution_allowed=True,
               final_scheme="", ledger=None, planner=None):
    """写入 canonical VDC lock（`<run_dir>/result.json`）。

    生产路径由真实 VDC 产出；此处提供 deterministic integration 所需的等价写入，
    **不改变** Orchestrator 的读取语义（它只读该文件）。
    """
    os.makedirs(run_dir, exist_ok=True)
    lock = {"state": state, "execution_allowed": execution_allowed,
            "final_scheme": final_scheme, "ledger": ledger or [],
            "team": {"planner": planner or DEFAULT_PLANNER}}
    with open(os.path.join(run_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(lock, f, ensure_ascii=False)
    return lock


def write_task_scripts(scripts, path):
    """把 deterministic 任务脚本写入 workspace 下的 sandbox 目录（仅 integration 用）。"""
    os.makedirs(path, exist_ok=True)
    for name, content in (scripts or {}).items():
        with open(os.path.join(path, name), "w", encoding="utf-8") as f:
            f.write(content)
    return path


class DeterministicTaskContextAmbiguous(Exception):
    """deterministic fixture 的 task identity 无法唯一确定 —— fail closed。"""


def route_from_workboard(db_path):
    """Phase 4A deterministic fixture 的 task identity 来源。

    只读 canonical Workboard 的结构化状态：**恰好一个 `state='RUNNING'` 的 task**。
    绝不解析 prompt 文本（rendered brief 不是程序身份接口）。
    0 或 >1 RUNNING 一律 fail-closed。
    """
    import sqlite3
    con = sqlite3.connect(db_path)
    try:
        rows = [r[0] for r in con.execute(
            "SELECT task_id FROM tasks WHERE state='RUNNING'")]
    finally:
        con.close()
    if len(rows) != 1:
        raise DeterministicTaskContextAmbiguous(
            "DETERMINISTIC_TASK_CONTEXT_AMBIGUOUS: RUNNING count=%d" % len(rows))
    return rows[0]

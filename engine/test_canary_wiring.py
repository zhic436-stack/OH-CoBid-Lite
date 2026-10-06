"""2-2A WP-1..WP-8：ZERO-REAL-CALL wiring proof。

证明 2-2 的 `KeyError('agent_id')` 断点已被**机械穿过**，且断言链不依赖"完美 dict"。
全部用例 `real_provider_calls` 必须严格为 0（任何真实连接都会被 tripwire 打成失败）。
"""

import hashlib
import json
import os
import socket
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import gateway                            # noqa: E402
import orchestrator as orch               # noqa: E402
import registry                           # noqa: E402
import run_real_provider_canary_2_2A as runner   # noqa: E402
import vdc_run                            # noqa: E402
import workboard as wb_mod                # noqa: E402
from test_orchestration import (PLANNER, SCHEME, _default_tasks, board_of, make_env)   # noqa: E402

OBJECTIVE = open(os.path.join(HERE, "canary", "2-2", "fixtures", "objective.txt"),
                 encoding="utf-8").read()
RUNNER_SRC = open(os.path.join(HERE, "run_real_provider_canary_2_2A.py"),
                  encoding="utf-8").read()
CONSUMER_FIELDS = ("agent_id", "model", "family", "provider", "base", "key")
REAL_CALLS = []            # WP-8 计数器


def _tripwire(*a, **kw):
    REAL_CALLS.append(1)
    raise AssertionError("ZERO_CALL_PREFLIGHT_LEAK：wiring proof 期间发生了真实网络连接")


@pytest.fixture(autouse=True)
def _no_real_provider(monkeypatch):
    REAL_CALLS.clear()
    monkeypatch.setattr(gateway.request, "urlopen", _tripwire)
    monkeypatch.setattr(socket.socket, "connect", _tripwire)
    monkeypatch.setattr(socket.socket, "connect_ex", _tripwire)
    yield
    assert REAL_CALLS == [], "ZERO_CALL_PREFLIGHT_LEAK"


@pytest.fixture(scope="module")
def binding():
    return runner.canonical_binding(OBJECTIVE, forced_level=1)


# ---------------- WP-1 canonical builder provenance ----------------


def test_WP1_runner_uses_canonical_builder_only():
    assert "vdc_run.prepare(" in RUNNER_SRC, "runner 必须经 canonical prepare 构造 team/agents"
    assert "registry.enrich(" not in RUNNER_SRC, "runner 不得自己 enrich 组装最终 agents map"
    assert '["agent_id"] =' not in RUNNER_SRC and "['agent_id'] =" not in RUNNER_SRC, \
        "runner 不得手工 patch schema"


def test_WP1_canonical_builder_source_identity():
    """canonical builder 在仓库中的真实位置（考古确认，不是猜）。"""
    src = open(os.path.join(HERE, "vdc_run.py"), encoding="utf-8").read()
    assert "def build_agents(doc, env, team):" in src
    assert "def prepare(" in src
    pd_src = open(os.path.join(HERE, "planner_dispatch.py"), encoding="utf-8").read()
    assert "vdc_run.build_agents(doc, env, team)" in pd_src, \
        "生产 planner 路径自身就用 canonical builder"


# ---------------- WP-2 required fields（字段集合从 consumer 代码读得） ----------------


def test_WP2_canonical_agents_carry_consumer_required_fields(binding):
    _doc, _env, team, agents, _chat = binding
    for mid in [team["planner"]] + list(team["critics"]) + list(team["verifiers"]):
        e = agents[mid]
        miss = [k for k in CONSUMER_FIELDS if k not in e]
        assert not miss, "canonical agent %s 缺 consumer 字段 %s" % (mid, miss)
        assert e["agent_id"] == mid


def test_WP2_consumer_really_reads_agent_id():
    """consumer 契约来自 `vdc_run.make_chat` 的 `_chat` 实现（实测，不是想象）。"""
    import inspect
    src = inspect.getsource(vdc_run.make_chat)
    for k in ('agent["agent_id"]', 'agent["model"]', 'agent["base"]', 'agent["key"]'):
        assert k in src, "consumer 读取的字段变了：" + k


# ---------------- WP-3 team mapping ----------------


def _availability(m):
    a = m.get("availability")
    return a.get("status") if isinstance(a, dict) else a


def test_WP3_team_mapping_consistent_and_gates_intact(binding):
    doc, _env, team, agents, _chat = binding
    by_id = {m["model_id"]: m for m in doc["models"]}
    pid = team["planner"]
    assert pid in agents and agents[pid]["participation"]["planner"] is True
    for c in team["critics"]:
        assert agents[c]["participation"]["critic"] is True
        assert by_id[c]["family"] != by_id[pid]["family"], "critic 必须与 planner 异构"
    for v in team["verifiers"]:
        assert agents[v]["participation"]["verifier"] is True
    assert team.get("heterogeneity_degraded") is False, "不得放松异构门"
    workers = [m["model_id"] for m in doc["models"]
               if (m.get("role_eligibility") or {}).get("worker") is True
               and str(_availability(m)) == "AVAILABLE"]
    assert workers == ["deepseek-chat"], workers
    # runner 不得改写 provider/family metadata
    for mid, e in agents.items():
        if mid in by_id:
            assert e["family"] == by_id[mid]["family"]
            assert e["provider"] == by_id[mid]["provider"]


def test_WP3_reviewer_is_heterogeneous_to_worker(binding):
    doc, _env, team, _agents, _chat = binding
    by_id = {m["model_id"]: m for m in doc["models"]}
    worker = "deepseek-chat"
    rev = team["verifiers"][0]
    assert by_id[rev]["family"] != by_id[worker]["family"]


# ---------------- WP-4 serialization round-trip ----------------


def test_WP4_agents_map_survives_serialization_round_trip(binding):
    _doc, _env, team, agents, _chat = binding
    back = json.loads(json.dumps(agents, ensure_ascii=False))
    for mid in [team["planner"]] + list(team["critics"]) + list(team["verifiers"]):
        assert back[mid]["agent_id"] == agents[mid]["agent_id"]
        for k in CONSUMER_FIELDS:
            assert back[mid][k] == agents[mid][k]


# ---------------- WP-5 dispatch binding ----------------


def test_WP5_dispatch_receives_canonical_objects(tmp_path, binding):
    doc, _env, team, agents, chat = binding
    o = orch.Orchestrator(run_dir=str(tmp_path / "run"), workspace=str(tmp_path / "ws"),
                          doc=doc, agents=agents, planner_id=team["planner"],
                          planner_chat_fn=chat, worker_model="deepseek-chat",
                          reviewer_model=team["verifiers"][0])
    assert o.planner_id == team["planner"]
    assert o.agents[o.planner_id]["agent_id"] == team["planner"]
    assert o.planner_chat_fn is chat, "必须传 canonical chat adapter"
    assert o.doc is doc


# ---------------- WP-6 fake-chat dispatch traversal（穿过原 KeyError 位置） ----------------


class _Stop(Exception):
    pass


def test_WP6_fake_chat_traverses_dispatch_and_admits(tmp_path, binding):
    """用 **canonical** agents map + fake chat 边界，穿过 2-2 的 KeyError 断点。

    ★ 这里刻意**不用** `test_orchestration.make_env` 的 agents map：那套 fake harness 用
      `registry.enrich` 手工拼 map（缺 `agent_id`），只因它的 fake chat 忽略 agent 才没暴露。
      WP-6 必须用正式 run 同款的 canonical binding 才证明得了 wiring。
    """
    doc, _env, team, agents, _chat = binding
    calls = {"planner_chat": 0, "worker": 0}

    def fake_chat(agent, messages, temperature=0.2):
        # ★ 这正是 2-2 抛 KeyError('agent_id') 的位置：chat adapter 必须先取到 agent_id
        calls["planner_chat"] += 1
        assert agent["agent_id"] == PLANNER
        assert agent["model"] and agent["base"] and agent["key"]
        return json.dumps({"tasks": _default_tasks(), "coverage": {}},
                          ensure_ascii=False), {"prompt_tokens": 1, "completion_tokens": 1}

    env = make_env(tmp_path)                     # 提供 result.json(SCHEME) + workspace
    env["agents"] = agents                       # ← canonical（build_agents 扩了全部模型）
    env["planner_chat_fn"] = fake_chat           # 只替换 chat 边界

    def stop_before_worker(argv):
        calls["worker"] += 1
        raise _Stop()

    from test_orchestration import run_orch
    with pytest.raises(_Stop):
        run_orch(env, worker_runner=stop_before_worker)

    assert calls["planner_chat"] == 1, "planner chat 必须被真实调用一次（穿过原断点）"
    board = board_of(env)
    tasks = {r["task_id"]: r for r in board.all_tasks()}
    assert set(tasks) == {"T-A", "T-B", "T-C"}, tasks
    assert len(tasks) >= 2, "dispatch 必须 >=2 tasks"
    assert json.loads(tasks["T-B"]["deps"]) == ["T-A"], "必须存在 analysis→plan dependency"
    disp = json.load(open(os.path.join(env["run_dir"], "orchestration", "dispatch.json"),
                          encoding="utf-8"))
    assert disp["status"] == "DISPATCH_READY"
    assert REAL_CALLS == [], "WP-8：wiring proof 期间必须 0 真实请求"


def test_WP6_dispatch_is_admissible_by_workboard(tmp_path):
    board = wb_mod.Workboard(str(tmp_path / "b.db"))
    n = board.load_dispatch({"status": "DISPATCH_READY", "tasks": _default_tasks(),
                             "topo_order": ["T-A", "T-B", "T-C"]})
    assert n == 3 and len(board.all_tasks()) == 3


# ---------------- WP-7 negative control ----------------


def test_WP7_non_canonical_map_still_fails_closed():
    """缺 agent_id 的 map 必须继续 fail closed —— 我们没有把 consumer 改成自动补字段。"""
    bad = {"agent_id": "x"}          # 故意用错 key 名，模拟 2-2 的手工 map
    bad = {"model": "gpt-5.5", "family": "openai-gpt", "provider": "lingyu",
           "base_url": "http://x", "api_key": "k"}
    chat = vdc_run.make_chat()
    with pytest.raises(KeyError):
        chat(bad, [{"role": "user", "content": "hi"}])


def test_WP8_no_provider_leak_counter_is_zero():
    assert REAL_CALLS == []

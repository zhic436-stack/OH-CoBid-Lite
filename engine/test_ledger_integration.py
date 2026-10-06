"""④ 台账接入的三个集成缺口的回归测试（2026-09-27）。

覆盖：
  缺口1  worker_runtime.resolve_pack_arg：--pack 的 @3 CLI 入口（向后兼容 legacy / layered=@2）
  缺口2  worker 路径经 make_call_hook 写 calls/ 台账，model_call 事件带审计字段；
         R1 四字段三处一致能从真 run 核出 PASS（legacy 臂则 applicable=False）
  缺口3  vdc_resumable.chat 在 @3 pack 下算 key 不再抛 RunStoreError，且
         key 与台账记录共用 call_identity 的同一对 (sf, renderer_id)，replay 命中
"""

import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import canary_readiness as cr          # noqa: E402
import context_pack as cp              # noqa: E402
import event_log                       # noqa: E402
import gateway                         # noqa: E402
import resource_locks                  # noqa: E402
import run_store                       # noqa: E402
import vdc_resumable                   # noqa: E402
import worker_runtime as wr            # noqa: E402
import workspace as ws_mod             # noqa: E402

V3 = cp.make(cp.LAYERED_ID, cp.LAYERED_V3)
LEGACY = cp.legacy()
MSGS = [{"role": "system", "content": "S"}, {"role": "user", "content": "u"}]


# ---------------- 缺口1：--pack 的 @3 入口 ----------------

def test_resolve_pack_arg_matrix():
    assert wr.resolve_pack_arg("") == LEGACY
    assert wr.resolve_pack_arg("legacy") == LEGACY
    # 向后兼容：旧的 "layered" 语义就是 @2（逐字节保留旧行为）
    assert wr.resolve_pack_arg("layered") == {"id": cp.LAYERED_ID, "version": cp.LAYERED_V2}
    assert wr.resolve_pack_arg("layered-context@3") == V3
    # 形状错 / 实现不存在都必须显式失败，禁止 fallback
    with pytest.raises(cp.PackDeclarationCorrupt):
        wr.resolve_pack_arg("no-version-here")
    with pytest.raises(cp.PackVersionUnavailable):
        cp.resolve(wr.resolve_pack_arg("layered-context@9"))


# ---------------- 缺口2：worker 路径写 calls/ 台账 ----------------

TASK = {"task_id": "T-LEDGER", "objective": "o", "deliverables": ["d"], "dependencies": [],
        "required_capabilities": ["coding"], "required_tools": [],
        "evidence": ["python test_port.py"], "affected_resources": ["port_util.py"]}


def _setup_worker(tmp_path, pack):
    # 本测试只验证「模型调用已记账」：worker 收到的输出解析不了就结束，
    # 不会真正读写任何资源文件，因此 workspace 只需存在、无需种子文件。
    root = str(tmp_path / "ws")
    os.makedirs(root, exist_ok=True)
    db = str(tmp_path / "state.db")
    locks = resource_locks.ResourceLocks(db, root=root)
    locks.acquire("W", TASK["affected_resources"])
    ws = ws_mod.Workspace(root, task_id=TASK["task_id"],
                          declared_resources=TASK["affected_resources"],
                          locks=locks, owner="W", require_lock=True)
    log = event_log.EventLog(str(tmp_path / "log"), stream_id=TASK["task_id"])
    agent = {"agent_id": "W", "model": "stub", "family": "stub"}
    journal = wr.open_journal(str(tmp_path / "journal"), TASK["task_id"], pack)
    rt = wr.WorkerRuntime(TASK, "", ws, log, agent,
                          lambda a, m, temperature=0.2: ("不是 JSON", {"prompt_tokens": 1,
                                                                       "completion_tokens": 1}),
                          max_steps=1, log_fn=lambda *a: None, pack=pack,
                          call_hook=wr.make_call_hook(journal, pack))
    return rt, journal, log


def test_worker_v3_pack_writes_ledger_and_r1_passes(tmp_path):
    rt, journal, log = _setup_worker(tmp_path, V3)
    out = rt.run()                      # 模型输出解析不了也会走完 1 步；关键是调用已记账
    assert out["status"] == "UNRESOLVED"
    calls = journal.calls()
    assert len(calls) == 1, "worker 路径的模型调用必须写进 calls/ 台账"
    rec = calls[0]
    assert rec["memo_scheme"] == 2
    assert rec["renderer_id"] == cp.RENDERER_V3
    assert rec["semantics_fingerprint"] == rt.semantics_fingerprint
    # model_call 事件与台账同源（同一对值，不允许两处手写）
    ev = [e for e in log.derive(["model_call"])][0]
    assert ev["payload"]["semantics_fingerprint"] == rec["semantics_fingerprint"]
    assert ev["payload"]["renderer_id"] == rec["renderer_id"]
    # R1 四字段三处一致：manifest / 台账 / memo key（=文件名）全部能核
    r1 = cr.check_pack_identity(journal.run_dir, expected_pack=V3,
                                expected_renderer=cp.RENDERER_V3)
    assert r1["verdict"] == "PASS" and r1["applicable"] is True, r1
    assert r1["audit_complete"] is True, r1


def test_worker_legacy_pack_records_absence_not_omission(tmp_path):
    rt, journal, _ = _setup_worker(tmp_path, LEGACY)
    rt.run()
    rec = journal.calls()[0]
    # legacy：scheme 1 不用语义指纹 ⇒ 记 None（「不适用」是结论，「缺席」不是）
    assert rec["memo_scheme"] == 1
    assert rec["renderer_id"] is None and "renderer_id" in rec
    assert rec["semantics_fingerprint"] is None and "semantics_fingerprint" in rec
    r1 = cr.check_pack_identity(journal.run_dir, expected_pack=LEGACY, expected_renderer=None)
    assert r1["verdict"] == "PASS" and r1["applicable"] is False
    assert r1["audit_complete"] is False, "legacy 的 renderer/sf 两栏不适用，不得读成「已核对」"


def test_worker_journal_reuses_existing_run(tmp_path):
    pack = LEGACY
    j1 = wr.open_journal(str(tmp_path / "journal"), TASK["task_id"], pack)
    j2 = wr.open_journal(str(tmp_path / "journal"), TASK["task_id"], pack)
    assert j1.run_dir == j2.run_dir and j1.context_pack == j2.context_pack


# ---------------- 缺口3：vdc_resumable.chat 在 @3 下可用 ----------------

def _fake_gateway_call(entry, messages, temperature=0.3, max_tokens=1500, retries=1, **kw):
    return {"ok": True, "provider": "fake", "model": entry["model"],
            "family": entry["family"], "content": "REPLY", "tool_calls": None,
            "usage": {"input": 1, "output": 2}, "latency_ms": 1}


def test_vdc_resumable_v3_chat_key_and_replay(tmp_path, monkeypatch):
    runs_root = str(tmp_path / "runs")
    store = run_store.RunStore(runs_root, run_id="R-V3", context_pack=V3)
    store.start(meta={})
    monkeypatch.setattr(gateway, "call", _fake_gateway_call)

    rr = vdc_resumable.ResumableRun("任务", run_id="R-V3", runs_root=runs_root)
    assert rr.pack == V3
    agent = {"agent_id": "A", "model": "stub", "family": "stub",
             "base": "http://x", "key": "k"}
    # 回归点：旧代码在这里对 @3 抛 "使用 scheme 2，但调用方没有提供 prompt_semantics_fingerprint"
    txt, usage = rr.chat(agent, MSGS)
    assert txt == "REPLY" and rr.called == 1
    rec = rr.store.calls()[0]
    assert rec["renderer_id"] == cp.RENDERER_V3 and rec["semantics_fingerprint"]
    # replay：同输入命中台账，0 次真实调用
    txt2, _ = rr.chat(agent, MSGS)
    assert txt2 == "REPLY" and rr.called == 1 and rr.replayed == 1
    assert len(rr.store.calls()) == 1


def test_vdc_resumable_legacy_chat_unchanged(tmp_path, monkeypatch):
    """legacy 路径的行为不许被本次接线改变：sf=None、key 与 P0 公式一致。"""
    runs_root = str(tmp_path / "runs")
    store = run_store.RunStore(runs_root, run_id="R-L", context_pack=LEGACY)
    store.start(meta={})
    monkeypatch.setattr(gateway, "call", _fake_gateway_call)

    rr = vdc_resumable.ResumableRun("任务", run_id="R-L", runs_root=runs_root)
    agent = {"agent_id": "A", "model": "stub", "family": "stub",
             "base": "http://x", "key": "k"}
    txt, _ = rr.chat(agent, MSGS)
    rec = rr.store.calls()[0]
    assert rec["semantics_fingerprint"] is None and rec["renderer_id"] is None
    key = run_store.RunStore.call_key(rr.phase, "A", "stub", "stub", MSGS)
    assert rec["key"] == key

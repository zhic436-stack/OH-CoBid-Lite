"""P0 验收：可恢复的 Run 持久化（judged 判据用户 2026-09-23 预先登记，跑完不改）。

 1. 正常 run 每个状态转换都会产生可读 checkpoint
 2. 任意指定一步模拟进程退出
 3. 新进程通过 run_id 找到最后一次完整 checkpoint
 4. resume 后不重复已经成功的模型调用
 5. Objection Ledger / Evidence / Lock 状态完整保持
 6. 损坏 / 半写 checkpoint 不会被当成有效状态
 7. workflow fingerprint 不一致时拒绝静默恢复
 8. 全过程零新增第三方依赖
 9. 原子提交不做 EXDEV -> copy+delete 降级：临时文件强制与目标同目录同卷，真出现跨卷必须直接失败
10. 观察失败可吞，持久化失败必须阻止 step commit（不能被 on_event 的 try/except 吞掉）
"""

import ast
import json
import os
import re
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import fake_models       # noqa: E402
import run_store         # noqa: E402
import vdc_lite          # noqa: E402
import vdc_resumable     # noqa: E402

TASK = "给 get_port(config) 一个满足需求的实现：没有 port 键或值为 None 时用 8080。"
PY = sys.executable
CHILD_ENV = dict(os.environ, PYTHONIOENCODING="utf-8", COBID_FAKE_MODELS="1")

EXPECTED_STEPS = ["team_built", "planner_done", "critics_done",
                  "evidence_done", "repair_done", "lock"]
TOTAL_CALLS = 5          # planner + critic + verifier + repair + verifier
CALLS_BEFORE_STEP = {1: 0, 2: 1, 3: 2, 4: 3, 5: 5}


@pytest.fixture(autouse=True)
def _offline_models():
    # 装假模型；用完必须还原，否则会污染同一次 pytest 会话里的其它测试文件
    # （fake_models.install() 换掉的是 gateway.call 这个模块级属性）
    import gateway
    saved = gateway.call
    fake_models.install()
    try:
        yield
    finally:
        gateway.call = saved


def quiet(*a):
    pass


def offline_run(root, **kw):
    r = vdc_resumable.ResumableRun(TASK, forced_level=1, runs_root=root, log=quiet, **kw)
    return r, r.run()


def spawn(root, tmp_path, args):
    task_file = tmp_path / "task.txt"
    if not task_file.exists():
        task_file.write_text(TASK, encoding="utf-8")
    cmd = ([PY, os.path.join(HERE, "vdc_resumable.py")] + args
           + ["--task-file", str(task_file), "--level", "1", "--runs-root", root])
    p = subprocess.run(cmd, cwd=HERE, env=CHILD_ENV, capture_output=True, timeout=240)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def parse_counts(out):
    m = re.search(r"新增模型调用 (\d+) 次；从台账复用 (\d+) 次；checkpoint (\d+) 个", out)
    assert m, "子进程输出无法解析:\n" + out
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def open_store(root, run_id):
    return run_store.RunStore.open(root, run_id, wf_fingerprint=vdc_resumable.wf_fingerprint())


# ---------------- 判据 1 ----------------

def test_c1_every_transition_produces_a_readable_checkpoint(tmp_path):
    root = str(tmp_path / "runs")
    r, res = offline_run(root)
    steps = r.store.valid_steps()
    assert [s["step_id"] for s in steps] == EXPECTED_STEPS
    assert res["state"] == "LOCK_RESOLVED"
    assert res["verification_grade"] == "VERIFIED"
    assert res["execution_allowed"] is True
    # 每个文件都能被独立读出来（这就是"可读 checkpoint"）
    sdir = os.path.join(r.store.run_dir, "steps")
    for name in sorted(os.listdir(sdir)):
        obj = run_store.read_checked_json(os.path.join(sdir, name))
        assert obj["run_id"] == r.store.run_id
        assert "state_before" in obj and "state_after" in obj and obj["checksum"]
    # 末步 checkpoint 必须完整承载 VDC 状态
    st = steps[-1]["state_after"]
    assert st["lock"] == "LOCK_RESOLVED"
    assert st["execution_allowed"] is True
    assert st["verification_grade"] == "VERIFIED"
    assert st["ledger"] and st["ledger"][0]["status"] == "RESOLVED"
    assert st["ledger"][0]["evidence_kind"] == "rule"
    assert st["ledger"][0]["evidence_executed"] is True


# ---------------- 判据 2 + 3 + 4 ----------------

@pytest.mark.parametrize("crash_at", [1, 2, 3, 4, 5])
def test_c2_c3_c4_crash_at_any_step_then_resume(tmp_path, crash_at):
    root = str(tmp_path / ("runs-" + str(crash_at)))
    rc, out, err = spawn(root, tmp_path, ["run", "--crash-after-step", str(crash_at)])
    assert rc == 9, "期望进程猝死(9)，实际 " + str(rc) + "\n" + out + err

    runs = run_store.list_runs(root)
    assert len(runs) == 1
    run_id = runs[0]

    # 判据 2：崩溃点之前恰好有 crash_at 个完整 checkpoint，且没有半写残留
    s = open_store(root, run_id)
    assert len(s.valid_steps()) == crash_at
    assert s.latest_step()["seq"] == crash_at
    assert [n for n in os.listdir(os.path.join(s.run_dir, "steps")) if ".tmp-" in n] == []

    # 判据 3 + 4：新进程用 run_id 恢复，且不重复已经成功的模型调用
    rc2, out2, _ = spawn(root, tmp_path, ["resume", "--run-id", run_id])
    assert rc2 == 0, out2
    new_calls, replayed, steps_this_process = parse_counts(out2)
    assert replayed == CALLS_BEFORE_STEP[crash_at]
    assert new_calls + replayed == TOTAL_CALLS
    assert steps_this_process == len(EXPECTED_STEPS) - crash_at

    s2 = open_store(root, run_id)
    assert [x["step_id"] for x in s2.valid_steps()] == EXPECTED_STEPS
    assert len(s2.calls()) == TOTAL_CALLS      # 台账里没有任何重复调用
    assert s2.summary()["status"] == run_store.DONE


# ---------------- 判据 5 ----------------

def test_c5_ledger_evidence_and_lock_survive_recovery(tmp_path):
    base = str(tmp_path / "base")
    _, res_base = offline_run(base)

    root = str(tmp_path / "runs")
    rc, out, _ = spawn(root, tmp_path, ["run", "--crash-after-step", "3"])
    assert rc == 9
    run_id = run_store.list_runs(root)[0]
    rc2, out2, _ = spawn(root, tmp_path, ["resume", "--run-id", run_id])
    assert rc2 == 0, out2

    s = open_store(root, run_id)
    resumed_result = json.load(open(os.path.join(s.run_dir, "result.json"), encoding="utf-8"))

    for key in ("state", "verification_grade", "execution_allowed",
                "objections_total", "objections_resolved", "objections_rejected"):
        assert resumed_result[key] == res_base[key], key

    def _ledger_shape(res):
        return [(o["objection_id"], o["severity"], o["status"], o["raised_by"],
                 (o.get("evidence") or {}).get("kind"),
                 (o.get("evidence_result") or {}).get("kind"),
                 (o.get("evidence_result") or {}).get("passed")) for o in res["ledger"]]

    assert _ledger_shape(resumed_result) == _ledger_shape(res_base)
    assert resumed_result["final_scheme"] == res_base["final_scheme"]


# ---------------- 判据 6 ----------------

def test_c6_corrupt_checkpoint_is_never_treated_as_valid_state(tmp_path):
    root = str(tmp_path / "runs")
    rc, out, _ = spawn(root, tmp_path, ["run", "--crash-after-step", "3"])
    assert rc == 9
    run_id = run_store.list_runs(root)[0]
    sdir = os.path.join(root, run_id, "steps")

    last = sorted(n for n in os.listdir(sdir) if n.endswith(".json"))[-1]
    p = os.path.join(sdir, last)
    raw = open(p, "rb").read()
    with open(p, "wb") as f:                       # 1) 半写：截断成半个 JSON
        f.write(raw[: len(raw) // 2])
    with open(os.path.join(sdir, "9999-lock.json.tmp-deadbeef"), "w",
              encoding="utf-8") as f:              # 2) 半写临时文件
        f.write('{"半写')

    s = open_store(root, run_id)
    info = s.resume()
    assert info["resume_from_seq"] == 2, "坏 checkpoint 必须被跳过"
    assert info["resume_from_step"] == "planner_done"
    assert len(info["corrupt"]) == 2
    assert len(s.valid_steps()) == 2

    rc2, out2, _ = spawn(root, tmp_path, ["resume", "--run-id", run_id])
    assert rc2 == 0, out2
    s2 = open_store(root, run_id)
    assert [x["step_id"] for x in s2.valid_steps()] == EXPECTED_STEPS   # 坏步被重写为完整步
    assert s2.summary()["status"] == run_store.DONE


# ---------------- 判据 7 ----------------

def test_c7_fingerprint_mismatch_refuses_silent_resume(tmp_path):
    root = str(tmp_path / "runs")
    r, _ = offline_run(root)
    bad = "deadbeef" * 8
    with pytest.raises(run_store.WorkflowFingerprintMismatch):
        run_store.RunStore.open(root, r.store.run_id, wf_fingerprint=bad)
    s = run_store.RunStore.open(root, r.store.run_id, wf_fingerprint=bad,
                                allow_fingerprint_change=True)
    assert s.resume()["resume_from_seq"] == len(EXPECTED_STEPS)


# ---------------- 判据 8 ----------------

def test_c8_zero_third_party_dependencies():
    std = set(sys.stdlib_module_names)
    local = {"gateway", "registry", "team_builder", "vdc_lite", "vdc_run",
             "run_store", "vdc_resumable", "fake_models", "desk", "config",
             # 0-2 新增的本地版本语义层（不是第三方依赖）
             "context_pack"}
    for name in ("run_store.py", "vdc_resumable.py", "fake_models.py"):
        tree = ast.parse(open(os.path.join(HERE, name), encoding="utf-8").read())
        mods = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                for a in n.names:
                    mods.add(a.name.split(".")[0])
            elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
                mods.add(n.module.split(".")[0])
        extra = mods - std - local
        assert not extra, name + " 引入了第三方依赖: " + str(sorted(extra))


# ---------------- 附带：副作用台账 + 半写注入 ----------------

def test_c9_completed_side_effect_is_not_repeated(tmp_path):
    root = str(tmp_path / "runs")
    r, _ = offline_run(root)
    key = "write-file:sandbox/port_util.py"
    assert r.store.side_effect_done(key) is False
    r.store.mark_side_effect(key, step_id="lock", meta={"note": "示例：文件已改过一次"})
    assert r.store.side_effect_done(key) is True


def test_c10_crash_inside_a_step_does_not_lose_the_call_journal(tmp_path):
    root = str(tmp_path / "runs")
    rc, out, err = spawn(root, tmp_path, ["run", "--crash-after-call", "2"])
    assert rc == 9, out + err
    run_id = run_store.list_runs(root)[0]
    s = open_store(root, run_id)
    assert len(s.valid_steps()) == 2          # team_built + planner_done 已提交
    assert len(s.calls()) == 2                # 但第 2 次调用已经记账，不会重花
    rc2, out2, _ = spawn(root, tmp_path, ["resume", "--run-id", run_id])
    assert rc2 == 0, out2
    new_calls, replayed, _ = parse_counts(out2)
    assert replayed == 2 and new_calls + replayed == TOTAL_CALLS
    assert len(open_store(root, run_id).calls()) == TOTAL_CALLS



# ---------------- 判据 9：原子提交不做降级 ----------------

def test_c11_replace_failure_is_not_downgraded_to_copy(tmp_path, monkeypatch):
    target = str(tmp_path / "x.json")

    def boom(a, b):
        raise OSError(18, "Invalid cross-device link")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(run_store.PersistError):
        run_store.atomic_write_json(target, {"a": 1})
    assert not os.path.exists(target), "失败时不允许留下半成品目标文件"
    assert [n for n in os.listdir(str(tmp_path)) if n.startswith(".tmp-")] == [], "临时文件必须被清理"


def test_c11b_tmp_file_is_created_next_to_the_target(tmp_path, monkeypatch):
    seen = {}
    real_replace = os.replace

    def spy(a, b):
        seen["tmp"] = a
        seen["dst"] = b
        return real_replace(a, b)

    monkeypatch.setattr(os, "replace", spy)
    target = str(tmp_path / "steps" / "0001-x.json")
    run_store.atomic_write_json(target, {"a": 1})
    assert os.path.dirname(os.path.abspath(seen["tmp"])) == os.path.dirname(os.path.abspath(target)), \
        "临时文件必须与目标同目录（否则 os.replace 可能跨卷）"


# ---------------- 判据 10：观察可吞、持久化不可吞 ----------------

def test_c12_persistence_failure_stops_the_run(tmp_path, monkeypatch):
    root = str(tmp_path / "runs")
    real = run_store.atomic_write_json

    def flaky(path, obj):
        if "planner_done" in os.path.basename(path):
            raise run_store.PersistError("模拟磁盘写失败")
        return real(path, obj)

    monkeypatch.setattr(run_store, "atomic_write_json", flaky)
    with pytest.raises(run_store.PersistError):
        offline_run(root)


def test_c13_telemetry_failure_is_swallowed_but_persist_failure_is_not():
    def telemetry_boom(kind, payload):
        raise ValueError("telemetry 坏了")

    vdc_lite._emit(telemetry_boom, "planner_done", {})      # 观察失败：吞掉，不抛

    class Fatal(Exception):
        fatal = True

    def persist_boom(kind, payload):
        raise Fatal("持久化失败")

    with pytest.raises(Fatal):
        vdc_lite._emit(persist_boom, "planner_done", {})

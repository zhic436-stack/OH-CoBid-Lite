"""运行期控制文件位置的守卫测试（2026-09-25 卫生补丁）。

不变式：**event log 与 locks db 是运行期控制文件，不是被测产物，必须在 workspace 之外。**
起因：2026-09-24 v1 的 A1 臂因 <ws>/locks.db-shm 被判"越界改动"、3 次 submit 被打回、整臂重跑。
本文件锁的是不变式本身，不是某一行实现；纪律是"推导不出安全位置就拒绝运行"，
**不是**把 locks.db* 加进噪音名单。
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import resource_locks
import worker_runtime as wr


def _ws(tmp_path, name="A1"):
    ws = os.path.join(str(tmp_path), "demo-ws", name)
    os.makedirs(ws, exist_ok=True)
    return ws


# ---------------- 位置判定 ----------------

def test_inside_workspace_boundaries(tmp_path):
    ws = os.path.join(str(tmp_path), "demo-ws", "A1")
    assert wr._inside_workspace(ws, ws) is True
    assert wr._inside_workspace(os.path.join(ws, "a", "b"), ws) is True
    assert wr._inside_workspace(os.path.join(ws, "locks.db"), ws) is True
    # 兄弟目录前缀陷阱：.../A1 与 .../A12 —— 朴素 startswith 会把后者误判成在内部
    assert wr._inside_workspace(os.path.join(str(tmp_path), "demo-ws", "A12", "locks.db"), ws) is False
    assert wr._inside_workspace(str(tmp_path), ws) is False


# ---------------- 默认值 ----------------

def test_default_log_dir_is_outside_workspace(tmp_path):
    ws = _ws(tmp_path)
    d = wr.default_log_dir(ws)
    assert not wr._inside_workspace(d, ws), "默认 log_dir 必须在 workspace 之外"
    assert os.path.basename(d) == "A1"
    assert wr.CONTROL_DIRNAME in d.split(os.sep)


def test_resolve_defaults_put_both_outside(tmp_path):
    ws = _ws(tmp_path)
    log_dir, locks_db, err = wr.resolve_control_paths(ws, "", "")
    assert err is None
    assert not wr._inside_workspace(log_dir, ws)
    assert not wr._inside_workspace(locks_db, ws)
    # 两类控制文件集中在一个已知位置：log_dir
    assert os.path.dirname(locks_db) == log_dir


def test_explicit_log_dir_outside_is_honoured(tmp_path):
    ws = _ws(tmp_path)
    outside = os.path.join(str(tmp_path), "runs", "a1")
    log_dir, locks_db, err = wr.resolve_control_paths(ws, outside, "")
    assert err is None
    assert log_dir == os.path.abspath(outside)
    assert locks_db == os.path.join(os.path.abspath(outside), "locks.db")


# ---------------- 拒绝语义 ----------------

def test_explicit_log_dir_inside_workspace_is_refused(tmp_path):
    ws = _ws(tmp_path)
    log_dir, locks_db, err = wr.resolve_control_paths(ws, os.path.join(ws, "_log"), "")
    assert err and "workspace 内" in err
    assert log_dir is None and locks_db is None


def test_explicit_locks_db_inside_workspace_is_refused(tmp_path):
    ws = _ws(tmp_path)
    # 这正是 2026-09-24 A1 臂的事故形态
    log_dir, locks_db, err = wr.resolve_control_paths(ws, "", os.path.join(ws, "locks.db"))
    assert err and "locks db" in err
    assert log_dir is None and locks_db is None


def test_cli_refuses_in_workspace_log_dir(tmp_path):
    """CLI 层：拒绝必须**在落盘之前**发生（返回码 5，不建任何目录）。"""
    ws = _ws(tmp_path)
    task_p = os.path.join(str(tmp_path), "task.json")
    with open(task_p, "w", encoding="utf-8") as f:
        json.dump({"task_id": "T1", "objective": "x", "evidence": [],
                   "affected_resources": []}, f)
    inside = os.path.join(ws, "_log")
    rc = wr.main(["run", "--task", task_p, "--workspace", ws, "--log-dir", inside])
    assert rc == 5
    assert not os.path.exists(inside), "拒绝路径不该留下任何目录"


# ---------------- 集成级守卫 ----------------

def test_control_files_really_land_outside_workspace(tmp_path):
    """按解析结果真的建一次锁库，然后扫 workspace —— 必须干净。"""
    ws = _ws(tmp_path)
    log_dir, locks_db, err = wr.resolve_control_paths(ws, "", "")
    assert err is None
    os.makedirs(log_dir, exist_ok=True)
    locks = resource_locks.ResourceLocks(locks_db, root=ws)
    locks.acquire("deepseek-chat", ["sandbox/port_util.py"])

    leaks = []
    for dirpath, _dirnames, filenames in os.walk(ws):
        for fn in filenames:
            if fn.startswith("locks.db"):
                leaks.append(os.path.join(dirpath, fn))
    assert leaks == [], "运行期控制文件泄漏进 workspace: %r" % leaks
    assert os.path.exists(locks_db), "锁库应当真的建在 log_dir 下"

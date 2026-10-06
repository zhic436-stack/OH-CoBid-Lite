"""V1-V5 的**离线夹具**（测试专用）。

★ 这里的 trajectory 与 policy 都是**夹具**，不是生产策略：
  按 D1 裁定，真实阈值只能由人写进 context_policy.json，夹具永不写回。
★ evidence_class = offline_fixture：这些数字不来自任何真实运行，
  不得用来支撑任何关于真实轨迹的结论（I9）。
"""

import hashlib

EVIDENCE_CLASS = "offline_fixture"

# 夹具策略：显式给出阈值，只为让 reset 真的发生从而可验证；
# T4/T5 故意留 disabled / unknown，以便验证"没配 ≠ 没问题"。
TEST_POLICY_BOUNDED = {
    "_note": "offline fixture only; never write into context_policy.json (D1)",
    "state_segment": {
        "segment_token_budget": 320,
        "max_deltas": 12,
        "reset_on_reject": True,
        "reset_on_failure": False,
        "reset_on_artifact_churn": False,
        "min_steps_remaining": None,
    },
}

# 对照臂：全部阈值缺省 => 永远不会 reset => 用来证明 V1 的"有界"不是自证。
TEST_POLICY_UNBOUNDED = {"_note": "control arm: all thresholds unknown"}

FAIL_AT = 4
REJECT_AT = 10


def _h(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def synthetic_trajectory(n_steps, cycle=6, fail_at=FAIL_AT, reject_at=REJECT_AT):
    """确定性合成轨迹：写/列目录/写/跑命令/读/读 六拍循环，位置固定地注入失败与驳回。"""
    pairs = []
    cur = {}
    for i in range(n_steps):
        m = i % cycle
        p = {"index": i, "assistant": "step %d action" % i, "user": "observation %d" % i}
        if m == 0:
            path = "sandbox/port_util.py"
            cur[path] = _h("port_util v%d" % i)
            p.update(kind="write_file", ok=True, path=path, sha256=cur[path], bytes=120 + i)
        elif m == 1:
            p.update(kind="list_dir", ok=True, path="sandbox/")
        elif m == 2:
            path = "sandbox/check_range.py"
            cur[path] = _h("check_range v%d" % i)
            p.update(kind="write_file", ok=True, path=path, sha256=cur[path], bytes=80 + i)
        elif m == 3:
            p.update(kind="run_command", ok=True, exit_code=0,
                     command="python check_range.py --port %d" % (7000 + i))
        elif m == 4:
            path = "sandbox/port_util.py"
            p.update(kind="read_file", ok=True, path=path, content_sha256=cur.get(path))
        else:
            path = "sandbox/check_range.py"
            p.update(kind="read_file", ok=True, path=path, content_sha256=cur.get(path))
        pairs.append(p)

    if 0 <= fail_at < len(pairs):
        pairs[fail_at] = dict(pairs[fail_at], kind="run_command", ok=False, exit_code=1,
                              command="python check_range.py --port 8000",
                              note="AssertionError: port 8000 not released")
    if 0 <= reject_at < len(pairs):
        pairs[reject_at] = dict(pairs[reject_at], kind="submit_rejected", ok=False,
                                problems=["missing header", "port not closed"],
                                note="resubmit required")
    for i, p in enumerate(pairs):
        p["index"] = i
    return pairs


def last_failure_before(pairs, k):
    """k 之前最后一次失败（供 V5 的针对性断言用）。"""
    for p in reversed(pairs[:k]):
        if p.get("ok") is False:
            return p
    return None

"""synthetic_long_horizon —— 确定性长时程 fixture（1-4）。

## 它的身份，必须写清楚

    kind                = synthetic_long_horizon_fixture
    is_real_workload    = **false**

它**不是** real workload，**不得**伪装成 real workload evidence。
目的只有一个：在 behavior / observation 被确定性固定的长轨迹上，观察
`legacy full-history` 与 `@3` 的 prompt growth 如何演化、reset 是否可重复。

## 生成规则（在**看任何长时程 token 结果之前**冻结）

- 完全确定性：只用 sha256 链生成文本，**不用时钟、不用随机数**；
- 复用**真实的 payload shape** 与**真实的装配器输入契约**
  （`ok` / `path` / `command` / `exit_code` / `content_sha256` / `sha256` / `assistant` / `user`）；
- 动作循环（固定周期 5），覆盖：
  `read_file`(新文件) → `write_file` → `run_command`(**成功**) → `run_command`(**失败**) → **reread**（刷新已看内容）
  ⇒ 既有 read/write/command、有成功也有失败、有重读、状态差分持续增长；
- 每条 observation 文本**有界且写实**（读 ~200-320 B、命令输出 ~60-120 B）。
  ★ **不通过复制越来越大的历史正文来人为制造 legacy 劣势** —— 那样测的是夹具，不是架构。

`MAX_SYNTHETIC_STEPS = 64`（安全上限；到顶仍不足 3 个 reset 就报 RESET_COVERAGE_INSUFFICIENT，
**不调 threshold 让实验通过**）。
"""

import hashlib
import json

MAX_SYNTHETIC_STEPS = 64
FIXTURE_KIND = "synthetic_long_horizon_fixture"


def _blob(tag, nbytes):
    """确定性伪文本，恰好 nbytes 个字符（无时钟、无随机）。"""
    parts, h = [], hashlib.sha256(tag.encode("utf-8")).hexdigest()
    while sum(len(p) for p in parts) < nbytes:
        parts.append(h)
        h = hashlib.sha256(h.encode("utf-8")).hexdigest()
    return "".join(parts)[:nbytes]


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _read_content(i):
    return ('"""mod_%02d —— synthetic fixture artifact"""\n\n' % i) + _blob("read%d" % i, 220) + "\n"


def _write_content(i):
    return ('"""mod_%02d —— synthetic fixture revision"""\n\n' % i) + _blob("write%d" % i, 180) + "\n"


def _pair(index, kind, path=None, command=None, exit_code=None, ok=True,
          content=None, stdout=None, stderr=None, note=None):
    """按真实 payload shape 造一对 (action, observation)。"""
    act = {"action": kind}
    if path is not None:
        act["path"] = path
    if command is not None:
        act["command"] = command
    if kind == "write_file":
        act["content"] = content
        assistant = json.dumps({"action": "write_file", "path": path, "content": content},
                               ensure_ascii=False)
    else:
        assistant = json.dumps(act, ensure_ascii=False)

    obs = {"ok": ok, "kind": kind}
    if path is not None:
        obs["path"] = path
    if command is not None:
        obs["command"] = command
    if exit_code is not None:
        obs["exit_code"] = exit_code
    if kind == "read_file":
        obs["content"] = content
    if kind == "run_command":
        obs["stdout"] = stdout or ""
        obs["stderr"] = stderr or ""
    if note:
        obs["note"] = note
    user = "观察结果：" + json.dumps(obs, ensure_ascii=False)

    p = {"index": index, "kind": kind, "ok": ok, "path": path, "command": command,
         "exit_code": exit_code, "assistant_raw": assistant, "user_raw": user,
         "assistant": assistant, "user": user, "request": act}
    if kind == "read_file":
        p["content_sha256"] = _sha(content)
    if kind == "write_file":
        p["sha256"] = _sha(content)
    return p


def build(steps):
    """生成 `steps` 对确定性 pair。同一 steps ⇒ 逐字节同一结果。"""
    n = max(0, min(int(steps), MAX_SYNTHETIC_STEPS))
    pairs = []
    for i in range(n):
        m = i % 5
        if m == 0:                                   # read_file 新文件
            path = "sandbox/mod_%02d.py" % i
            pairs.append(_pair(i, "read_file", path=path, content=_read_content(i)))
        elif m == 1:                                 # write_file
            path = "sandbox/mod_%02d.py" % i
            pairs.append(_pair(i, "write_file", path=path, content=_write_content(i)))
        elif m == 2:                                 # run_command 成功
            pairs.append(_pair(i, "run_command",
                               command="python -m pytest sandbox/test_mod_%02d.py -q" % i,
                               exit_code=0, ok=True,
                               stdout=".....\n5 passed in 0.0%d s\n" % (i % 9)))
        elif m == 3:                                 # run_command 失败（制造 last_failure）
            pairs.append(_pair(i, "run_command",
                               command="python -m pytest sandbox/test_mod_%02d.py -q" % i,
                               exit_code=1, ok=False,
                               stdout="F....\n1 failed\n",
                               stderr="AssertionError: synthetic failure at step %d\n" % i))
        else:                                        # reread（刷新已看内容）
            j = max(0, i - 4)
            path = "sandbox/mod_%02d.py" % j
            pairs.append(_pair(i, "read_file", path=path, content=_read_content(j)))
    return pairs


def fixture(steps):
    pairs = build(steps)
    core = [[p["index"], p["kind"], _sha(p["assistant_raw"]), _sha(p["user_raw"])]
            for p in pairs]
    return {
        "kind": FIXTURE_KIND,
        "is_real_workload": False,
        "disclaimer": "确定性合成轨迹，**不是** real workload，不得作为 real workload 证据。",
        "generation_rules_frozen": "周期 5 的 read/write/cmd-ok/cmd-fail/reread；"
                                   "确定性 sha256 文本；无时钟无随机；observation 有界写实；"
                                   "**不复制递增历史正文来制造 legacy 劣势**。",
        "max_synthetic_steps": MAX_SYNTHETIC_STEPS,
        "steps": len(pairs),
        "pairs": pairs,
        "fixture_digest": hashlib.sha256(json.dumps(core, ensure_ascii=False).encode("utf-8")).hexdigest(),
    }


def deterministic_check(steps):
    a, b = fixture(steps), fixture(steps)
    return {"repeated_generation_digest_identical":
            a["fixture_digest"] == b["fixture_digest"],
            "pair_bytes_identical":
            [(x["assistant_raw"], x["user_raw"]) for x in a["pairs"]]
            == [(x["assistant_raw"], x["user_raw"]) for x in b["pairs"]],
            "digest": a["fixture_digest"]}

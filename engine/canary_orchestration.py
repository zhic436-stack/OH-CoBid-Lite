"""canary orchestration boundary —— 让实验审计元数据在**任何真实 API 调用之前**就落进事件链。

## 为什么需要这一层

2026-09-27 的真实教训：`canary_readiness.py` 的三项检查（R1/R2/R3）**检查器自己是对的**，
但**真实 runner 从不产生它们要的证据**：

  - `record_policy_digest` / `check_freeze` 的全部调用点只有 canary_readiness.py（定义）、
    verify_canary_readiness.py（selftest 合成夹具）、test_canary_readiness.py（单测）；
  - 没有任何生产 runner 写 freeze bundle 或 start/end policy_digest。

于是发生了一次典型误判：*checker self-test PASS* 被读成 *production path integrated PASS*。
本文件存在的唯一目的，是把第二层做实。

## 证据层级（用户 2026-09-27 裁定，禁止混用）

    checker_verified   检查器自己有效（selftest / 负向对照全 FAIL）
    production_wired   真实 runner 确实产生检查所需证据      <-- 本文件的目标
    run_verified       某一次正式 run 真正通过检查

本文件只负责第二层。它**不**把任何 run 说成第三层。

## 边界（只做接线，不改语义）

- 本文件**不在** `vdc_resumable.MODULES` 里（已核对）⇒ 新增本文件**不改变任何 workflow fingerprint**；
- 不修改 `run_store` 的 key 算法 / memo body / legacy 与 @2 语义；
- 不修改 `context_policy.json`；
- 事件类型是本层新增的，`event_log` 也不在 MODULES 里。

## 两条不许含糊的记录纪律

1. **「配置了 seed」≠「provider 用了 seed」。** gateway.call 的请求体只有
   `{model, messages, temperature, max_tokens}`，从不发送 `seed`。所以 freeze bundle 里
   与 provider 采样有关的参数一律记 `not_sent`，**不制造假的 frozen value**。
   `seed` 字段记的是**两臂共享的实验种子标签**，不是采样种子 —— 这一点在 bundle 里写明。
2. **`seed` 不是** 也不得被读成确定性的来源。

零新增第三方依赖。
"""

import hashlib
import json
import os

import canary_readiness as cr
import context_pack as cp
import event_log
import run_store

ROOT = os.path.dirname(os.path.abspath(__file__))

FREEZE_KIND = "freeze_recorded"
FINALIZE_KIND = "canary_finalized"

VERDICT_PASS = "PASS"
VERDICT_FAIL = "FAIL"
CANARY_INVALID = "CANARY_INVALID"

# 生成参数的四种状态。**不允许出现第五种，也不允许用 None 冒充。**
SENT = "sent"
NOT_SENT = "not_sent"
UNSUPPORTED = "unsupported"
INEFFECTIVE = "ineffective"

# gateway.call 实际构造进请求体的字段（gateway.py 的 body = {...}）。
# ★ 改 gateway 的请求体必须让 test_canary_orchestration 里那条「线上字节」测试失败，
#   从而强制 freeze bundle 同步更新 —— 这条是机检的，不是纪律口号。
WIRE_KEYS = ("model", "messages", "temperature", "max_tokens")

# 传输层方言（**不是生成参数**，不进入 NEVER_SENT_PARAMS 语义）：
# deepseek 系经 lingyuapi 中转为产出 content 必须显式关闭 thinking。
DIALECT_KEYS = ("thinking",)


# 传输层方言键（**不是生成参数**）：streaming transport 与 provider thinking 关闭。
# 仅当该 physical model 的部署元数据声明了对应方言时才会出现在请求体里。
def expected_wire_keys(model):
    """请求体键集：基础 wire_keys ∪（该 physical model 声明的传输层方言）。仍逐字严格相等。"""
    keys = set(WIRE_KEYS)
    m = str(model or "")
    if m.startswith("deepseek") or "glm" in m or m.startswith("gpt-5.5"):
        keys.add("stream")                  # 该 physical model 的部署元数据声明了 streaming transport
    if m.startswith("deepseek") or m.startswith("gpt-5.5"):
        keys |= set(DIALECT_KEYS)           # thinking: disabled（gpt-5.5 经该中转亦须显式关闭，否则 60s 被切）
    return sorted(keys)

# 本项目**从不发送**的生成参数。记 not_sent，不得写成 frozen value。
NEVER_SENT_PARAMS = ("seed", "top_p", "top_k", "presence_penalty", "frequency_penalty",
                     "reasoning_effort", "response_format", "stop", "n", "logprobs",
                     "seed_source", "deterministic")

# 两臂之间唯一允许不同的两项（与 canary_readiness.ALLOWED_ARM_DIFFERENCES 同义，此处显式化）
ARM_VARIANT_FIELDS = ("pack", "renderer")


class OrchestrationError(Exception):
    """接线层拒绝运行。fail closed，不静默降级。"""


# ---------------- 生成配置：只报告**实际发送**的 ----------------


def generation_config(entry, temperature, max_tokens, declared=None):
    """报告实际发送的生成配置 + 被声明却未发送的参数。

    `declared` 是调用方*以为*在用的参数（如 seed=0）。gateway 不发送它 ⇒ 状态必须是 not_sent。
    """
    sent = {"model": entry.get("model"),
            "temperature": temperature,
            "max_tokens": max_tokens}
    params = {k: {"value": v, "status": SENT} for k, v in sent.items()}
    for name in NEVER_SENT_PARAMS:
        params[name] = {"value": None, "status": NOT_SENT,
                        "note": "gateway.call 的请求体里没有该字段"}
    declared_but_not_sent = []
    for name, v in (declared or {}).items():
        if name in sent:
            continue
        declared_but_not_sent.append(name)
        params[name] = {"value": v, "status": NOT_SENT,
                        "note": "调用方声明了该参数，但 gateway.call 的请求体里没有它"}
    return {
        "wire_keys": list(WIRE_KEYS),
        "sent": sent,
        "params": params,
        "declared_but_not_sent": sorted(declared_but_not_sent),
        "backend": {"provider": entry.get("provider"), "family": entry.get("family"),
                    "base_url": entry.get("base_url")},
        "note": "只报告实际进入请求体的参数；seed/top_p 等一律 not_sent，不得读成「已固定」。",
    }


# ---------------- 工具契约：从 worker_runtime 的真实常量派生 ----------------


def tool_contract(allow=None, deny=None, action_kinds=None):
    """工具契约 = 动作类型 + 命令允许前缀 + 命令拒绝子串。

    从 `worker_runtime` 的真实常量派生，**不另抄一份**，否则契约摘要会与真实执行策略漂移。
    """
    import worker_runtime as wr
    return {"action_kinds": list(action_kinds or wr.ACTION_KINDS),
            "command_allow_prefixes": list(allow if allow is not None else wr.DEFAULT_ALLOW),
            "command_deny_substrings": list(deny if deny is not None else wr.DEFAULT_DENY)}


def tool_contract_digest(contract):
    """canonical 摘要：工具名/布尔值不足以覆盖 contract，所以对整份契约取摘要。"""
    return hashlib.sha256(run_store.canonical(contract).encode("utf-8")).hexdigest()


# ---------------- 被测工作区的内容摘要 ----------------


def _walk_files(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for fn in sorted(filenames):
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, root)
            out.append((rel, full))
    return out


def workspace_initial_digest(ws_root):
    """被测工作区的**内容**摘要：相对路径 + 文件内容。

    ★ 不含绝对路径 —— 两臂位于两个不同目录，而 R2 要求该字段逐字相同。
    ★ 排除 worker 口径下的噪声（__pycache__ / *.pyc / .tmp-*），
      否则跑一次 pytest 就会改写这个"初始"摘要，冻结就没有意义了。
    """
    import worker_runtime as wr
    h = hashlib.sha256()
    n = 0
    for rel, full in _walk_files(ws_root):
        rel_posix = rel.replace("\\", "/")
        if wr.is_noise(rel_posix):
            continue
        with open(full, "rb") as f:
            body = f.read()
        h.update(rel_posix.encode("utf-8") + b"\0")
        h.update(hashlib.sha256(body).digest())
        n += 1
    return h.hexdigest(), n


# ---------------- freeze bundle ----------------


def freeze_bundle(*, freeze_id, ws_root, entry, temperature, max_tokens, policy_path,
                  arm_pack, arm_renderer, task_id, steps_budget, scheme_text="",
                  declared_params=None, allow=None, deny=None, workspace_digest=None,
                  files_hashed=None):
    """canonical freeze bundle。pre-run 生成，写进事件链，之后不得改。

    字段覆盖用户裁定要求的最小集合：
      experiment/freeze identity / workspace_initial_digest / provider+model /
      **实际有效的** generation config / context policy digest /
      tool availability + tool contract identity / arm pack / arm renderer。
    """
    if not policy_path or not os.path.exists(policy_path):
        raise OrchestrationError("policy 文件不存在，拒绝生成 freeze bundle：" + str(policy_path))
    if not freeze_id:
        raise OrchestrationError("freeze_id 不能为空（两臂必须引用同一个 freeze identity）")

    tc = tool_contract(allow, deny)
    if workspace_digest is None:
        workspace_digest, files_hashed = workspace_initial_digest(ws_root)
    pol = cr.policy_digest(policy_path)
    if not pol:
        raise OrchestrationError("policy_digest 算不出来，拒绝运行")

    eff = None
    try:
        import context_manager as _cm
        import epoch_state as _es
        eff = _cm.load_policy(policy_path)
        reach = _es.reset_reachability(eff)
        eff_digest = _cm.effective_policy_digest(eff)
    except Exception as e:                                  # noqa: BLE001
        reach = {"basis": "unavailable", "error": repr(e)[:160]}
        eff_digest = None

    return {
        # ---- experiment / freeze identity ----
        "freeze_id": freeze_id,
        "task_id": task_id,
        "steps_budget": steps_budget,
        "scheme_text_sha256": hashlib.sha256((scheme_text or "").encode("utf-8")).hexdigest(),
        "scheme_text_len": len(scheme_text or ""),

        # ---- 1-5：reset 可达性必须能从 freeze 直接读出（不依赖外部文件是否还在）----
        "reset_reachability": reach,
        "effective_policy_digest": eff_digest,
        "historical_run_interpretation": (
            "freeze 里没有 state_segment / reset_reachability 痕迹 ⇒ 按 "
            "`legacy_missing_state_segment` 解释：当时配置路径不可达、reset 不可用；"
            "**不得**回填成 reset-enabled。"),

        # ---- R2 REQUIRED_FREEZE_FIELDS（逐项）----
        "workspace_initial_digest": workspace_digest,
        "workspace_files_hashed": files_hashed,
        "seed": freeze_id,          # ★ 实验种子标签（两臂相同）；不是 provider 采样种子
        "model": entry.get("model"),
        "temperature": temperature,
        "policy_digest": pol,
        "tool_availability": tc,

        # ---- 只允许两臂不同的两项 ----
        "pack": arm_pack,
        "renderer": arm_renderer,

        # ---- 如实记录 ----
        "provider": entry.get("provider"),
        "family": entry.get("family"),
        "policy_path": os.path.basename(str(policy_path)),
        "tool_contract_digest": tool_contract_digest(tc),
        "generation": generation_config(entry, temperature, max_tokens, declared_params),
        "seed_meaning": ("experiment seed label shared by both arms; "
                         "NOT a provider sampling seed (gateway.call never sends `seed`)"),
        "note": "freeze bundle 一经写入事件链即冻结；两臂只允许 pack / renderer 不同。",
    }


def verify_pair(bundle_a, bundle_b):
    """R2 的 arm-pair 裁决：两臂只允许 pack / renderer 不同，且必须共享 freeze_id。

    复用 canary_readiness.check_freeze（6 个必需字段逐项相等），再补两条它不覆盖的：
      - freeze_id 必须相同（「common freeze identity」）；
      - 除了 ARM_VARIANT_FIELDS，两臂其余顶层字段都必须相同。
    """
    base = cr.check_freeze(bundle_a, bundle_b)
    extra = []
    if bundle_a.get("freeze_id") != bundle_b.get("freeze_id"):
        extra.append({"field": "freeze_id",
                      "a": bundle_a.get("freeze_id"), "b": bundle_b.get("freeze_id")})
    keys = (set(bundle_a) | set(bundle_b)) - set(ARM_VARIANT_FIELDS) - {"note"}
    diffs = [k for k in sorted(keys) if bundle_a.get(k) != bundle_b.get(k)]
    verdict = VERDICT_PASS if (base["verdict"] == VERDICT_PASS and not extra and not diffs) else VERDICT_FAIL
    return {"verdict": verdict, "freeze": base, "identity_violations": extra,
            "unexpected_field_differences": diffs,
            "allowed_arm_differences": list(ARM_VARIANT_FIELDS),
            "note": "动作序列允许不同；只冻结任务环境。"}


# ---------------- 事件链：freeze → policy(start) → 执行 → policy(end) → terminal ----------------


def record_freeze(log_dir, bundle):
    """把 freeze bundle 写进事件链。**必须在任何模型调用之前**。"""
    el = event_log.EventLog(log_dir)
    return el.append(FREEZE_KIND, bundle)


def read_freeze(log_dir):
    el = event_log.EventLog(log_dir)
    for ev in el.events()[0]:
        if ev.get("kind") == FREEZE_KIND:
            return ev["payload"]
    return None


def check_three_way_policy(log_dir, frozen_digest):
    """机械验证 frozen == start == end。任一不等 ⇒ CANARY_INVALID（不重跑掩盖）。"""
    got = cr.check_policy_digests(log_dir)
    seen = got["observed"]
    start, end = seen.get("start"), seen.get("end")
    ok = bool(frozen_digest) and frozen_digest == start == end
    return {"verdict": VERDICT_PASS if ok else CANARY_INVALID,
            "frozen": frozen_digest, "start": start, "end": end,
            "start_end": got["verdict"],
            "note": "frozen_policy_digest == start_digest == end_digest 必须同时成立；"
                    "不等即该次 canary INVALID，**不重跑掩盖**。"}


def event_derived_step_count(log_dir):
    """从事件链推导步数（真实可审计来源），而不是相信任何自报数字。"""
    el = event_log.EventLog(log_dir)
    evs, _ = el.events()
    calls = [e for e in evs if e.get("kind") == "model_call"]
    actions = [e for e in evs if e.get("kind") in ("list_dir", "read_file", "write_file",
                                                   "run_command", "submit")]
    return {"model_call_events": len(calls), "action_events": len(actions)}


def finalize_run(log_dir, journal_root, run_id, status, extra=None):
    """明确 terminal state。step_count 来自事件链，不来自自报。

    worker-only 这个 runner mode **本来就不使用** journal 的 steps/ 与 side_effects/
    ⇒ 在 manifest 里**显式表达该语义**（not_applicable / event-derived），
    而不是制造假的 step 文件。目的：消除「RUNNING 到底是真没结束，还是 journal 没收尾」的歧义。
    """
    counts = event_derived_step_count(log_dir)
    el = event_log.EventLog(log_dir)
    payload = {"terminal_status": status,
               "step_count": counts["model_call_events"],
               "step_count_source": "event_log:model_call",
               "step_count_crosscheck": counts,
               "journal_finalized": False}
    # 先落事件（审计不依赖 manifest 是否可写）
    ev = el.append(FINALIZE_KIND, payload)

    jid = "worker-" + str(run_id)
    fin = None
    try:
        store = run_store.RunStore.open(journal_root, jid)
        fin = store.finish(status=status, extra={
            "runner_mode": "worker-only",
            "step_count": counts["model_call_events"],
            "step_count_source": "event_log:model_call",
            "step_count_crosscheck": counts,
            "steps_semantics": "not_applicable: worker-only runner 不 commit journal steps",
            "side_effects_semantics": "event-derived: 副作用事实在事件链里，不在 side_effects/",
            "canary_finalized_event": ev["event_id"],
            "finalized_by": "canary_orchestration.finalize_run",
            **(extra or {}),
        })
    except Exception as e:                                  # noqa: BLE001
        payload["journal_error"] = repr(e)[:200]
    return {"event": ev, "manifest": fin, "step_count": counts}


# ---------------- 一个臂的完整规范序列 ----------------


def run_arm(*, freeze_id, ws_root, log_dir, journal_root, task_file, pack, pack_label,
            entry, policy_path, renderer=None, temperature=0.2, max_tokens=3000,
            steps=12, seed_dir=None, seed_into=None, scheme_file="", runner=None,
            declared_params=None, allow=None, deny=None, task_id=None):
    """seed → freeze → policy(start) → 执行 → policy(end) → terminal。

    `runner` 是执行相唯一的接缝：
      - 生产默认 = `worker_runtime.main(argv)`；
      - 离线测试注入「真 WorkerRuntime + 假模型」，于是能在 **0 次真实调用**下走同一条装置路径。
    """
    import worker_runtime as wr
    import workspace as ws_mod

    ws_root = os.path.abspath(ws_root)
    log_dir = os.path.abspath(log_dir)
    journal_root = os.path.abspath(journal_root or os.path.join(log_dir, "journal"))

    if wr._inside_workspace(log_dir, ws_root):
        raise OrchestrationError("log_dir 落在 workspace 内，拒绝运行：" + log_dir)

    task = json.load(open(task_file, "r", encoding="utf-8"))
    task_id = task_id or task.get("task_id")
    scheme_text = ""
    if scheme_file:
        scheme_text = open(scheme_file, "r", encoding="utf-8").read()

    # 1) 工作区物化（必须在算 workspace_initial_digest 之前）—— ★ D1 接线
    #    修正原缺陷：旧实现只 makedirs + seed()，而 seed() **静默返回 0**；
    #    seed_dir 缺失/为空时 harness 无法察觉"输入从未落地" ⇒ 真实 Worker 无输入可读
    #    ⇒ 产出为空 ⇒ 被 WorkerRuntime 程序契约打回 ⇒ ReviewGate 永不被进入
    #    （2-2C CANARY3_WORKSPACE_NOT_SEEDED，硬证据 workspace_entries=[]）。
    #    现在一律走 workspace-materialization@1，fail-closed。
    mat = materialize_execution_workspace(
        ws_root=ws_root, seed_dir=seed_dir, seed_into=seed_into or None,
        task_id=task_id, log_dir=log_dir)

    # 2) freeze bundle（pre-run，含 workspace 初始内容摘要）
    bundle = freeze_bundle(freeze_id=freeze_id, ws_root=ws_root, entry=entry,
                           temperature=temperature, max_tokens=max_tokens,
                           policy_path=policy_path, arm_pack=pack, arm_renderer=renderer,
                           task_id=task_id, steps_budget=steps, scheme_text=scheme_text,
                           declared_params=declared_params, allow=allow, deny=deny)

    # 3) freeze recorded  →  4) policy_digest(start)
    record_freeze(log_dir, bundle)
    cr.record_policy_digest(log_dir, "start", policy_path)

    # 5) 执行
    out_path = os.path.join(log_dir, "worker-out.json")
    run_error = None
    rc = None
    try:
        if runner is None:
            # 本层已经负责 seed ⇒ **不再**给 worker 传 --seed（否则 seed 两次，初始摘要就不成立了）
            argv = ["run", "--task", os.path.abspath(task_file), "--workspace", ws_root,
                    "--steps", str(steps), "--pack", pack_label, "--model", entry.get("model"),
                    "--log-dir", log_dir, "--out", out_path]
            if scheme_file:
                argv += ["--scheme-file", os.path.abspath(scheme_file)]
            rc = wr.main(argv)
        else:
            rc = runner(ws_root=ws_root, log_dir=log_dir, task=task, pack=pack,
                        pack_label=pack_label, entry=entry, steps=steps, out_path=out_path)
    except BaseException as e:                              # noqa: BLE001
        # ★ 执行失败**也必须**收尾：否则留下一个"看起来还在跑"的 RUNNING journal，
        #   下一次读的人无法区分「真没结束」和「装置崩了」。审计事件一律保留。
        run_error = repr(e)[:300]
        rc = -1

    out = None
    if os.path.exists(out_path):
        try:
            out = run_store.read_checked_json(out_path)
        except Exception:                                   # noqa: BLE001
            out = json.load(open(out_path, "r", encoding="utf-8"))

    # 6) policy_digest(end)  →  7) terminal / finalization（无论成败都执行）
    cr.record_policy_digest(log_dir, "end", policy_path)
    status = (out or {}).get("status") or ("ERRORED" if run_error else
                                           ("FAILED" if rc else "UNKNOWN"))
    fin = finalize_run(log_dir, journal_root, task_id, status,
                       extra={"freeze_id": freeze_id, "pack": pack_label,
                              "worker_rc": rc, "run_error": run_error,
                              "out_present": out is not None})

    # 8) 三维 policy 裁决
    pol = check_three_way_policy(log_dir, bundle["policy_digest"])
    chain = event_log.EventLog(log_dir).verify()

    return {
        "freeze_id": freeze_id,
        "pack": pack_label,
        "bundle": bundle,
        "worker_rc": rc,
        "run_error": run_error,
        "ok": bool(not run_error and rc == 0 and (out or {}).get("ok")),
        "out": out,
        "terminal": status,
        "finalization": fin,
        "policy": pol,
        "event_chain": chain,
        "log_dir": log_dir,
        "ws_root": ws_root,
    }


# ---------------- 证据层级 ----------------


def evidence_levels(r1=None, r2=None, r3=None, production_wired=False):
    """把三层证据显式分开报告，禁止把 checker 自测读成生产集成。

    ★ 这**不是**新增指标，而是修正证据层级：
      checker_verified  —— 检查器自身有效（selftest / 负向对照全 FAIL）
      production_wired  —— 真实 runner 确实产生了检查所需证据
      run_verified      —— 某一次正式 run 真正通过检查
    """
    return {
        "checker_verified": {"R1": True, "R2": True, "R3": True,
                            "note": "由 verify_canary_readiness.py --selftest 的 3 条负向对照证明"},
        "production_wired": {"R1": "evidenced", "R2": bool(production_wired), "R3": bool(production_wired),
                            "note": "R1 可有真实 run 证据；R2/R3 由本层接线后为 True"},
        "run_verified": {"R1": (r1 or {}).get("audit_complete"),
                         "R2": r2, "R3": (r3 or {}).get("verdict")},
        "formal_canary": "NOT_YET_RUN",
    }

# ---------------- 执行前工作区物化（D1 接线；workspace-materialization@1） ----------------


def materialize_execution_workspace(*, ws_root, seed_dir, seed_into, task_id, log_dir=None):
    """执行准备阶段的**唯一**工作区物化入口（harness ownership）。

    ownership：本函数只负责 workspace 建立 + 输入播种 + 必需输入校验，
    **绝不**创建 Worker output / 伪造 deliverable / 修改 submission。

    fail-closed（见 workspace_materialization.FAILURE_CODES）；记录写入 `log_dir`（workspace 之外）。
    """
    import workspace_materialization as wm_mod
    res = wm_mod.prepare(ws_root, task_id=task_id, seed_source=seed_dir,
                         into=seed_into, must_exist=False)
    if log_dir:
        try:
            os.makedirs(log_dir, exist_ok=True)
            rec = dict(res)
            rec["recorded_at"] = __import__("time").strftime("%Y-%m-%d %H:%M:%S")
            with open(os.path.join(log_dir, "workspace-materialization.json"), "w",
                      encoding="utf-8") as f:
                json.dump(rec, f, ensure_ascii=False, indent=2, sort_keys=True)
        except OSError:
            pass          # 审计记录写失败不改变物化结论
    return res

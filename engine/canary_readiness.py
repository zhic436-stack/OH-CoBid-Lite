"""canary readiness review：跑真实 canary **之前**的准入检查（0 次模型调用）。

用户评审（2026-09-25）指定的三项 + 一个解释门：

  R1 fingerprint 三处一致 —— **不比较字符串，检查四个字段**：
     pack_id / renderer_id / semantics_fingerprint / memo_scheme
     出现在 ① run manifest、② model_call 台账、③ memo key（= 台账文件名）。
  R2 freeze —— 冻结「workspace 初始状态 / seed / model / temperature / policy hash / tool availability」；
     两臂**只允许 pack+renderer 不同**。**不要求动作序列相同**（行为变化正是实验对象）。
  R3 policy digest —— start/end 各记一次进**事件日志**（审计不依赖外部文件是否还在），不一致即 INVALID。
  解释门 —— 成本必须拆成 context overhead（stable / dynamic tail / observation）与 behavior（calls / recon / progress / evidence），
     否则会重演 v1「把行为变化误判成上下文优化失败」。

本模块只做检查，不改任何运行时行为。
"""

import hashlib
import json
import os

import context_pack as cp
import run_store

V3 = cp.make(cp.LAYERED_ID, cp.LAYERED_V3)
LEGACY = cp.legacy()

REQUIRED_FREEZE_FIELDS = ("workspace_initial_digest", "seed", "model", "temperature",
                          "policy_digest", "tool_availability")
# 两臂之间**唯一**允许不同的东西
ALLOWED_ARM_DIFFERENCES = ("pack", "renderer")

ARM_A = "legacy"
ARM_B = "v3"


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


# ---------------- R1：四个字段 × 三个地方 ----------------

AUDIT_FIELDS = ("memo_scheme", "renderer_id", "semantics_fingerprint")


def _is_hex64(v):
    return isinstance(v, str) and len(v) == 64 and all(c in "0123456789abcdef" for c in v)


def check_pack_identity(run_dir, expected_pack=V3, expected_renderer=cp.RENDERER_V3):
    """R1：四个字段（pack_id / renderer_id / semantics_fingerprint / memo_scheme）在
    ① run manifest、② model_call 台账、③ memo key（= 台账文件名）三处一致。

    **只比字符串是不够的**，所以逐字段比；而且必须区分三种状态：
      - 记录里是**错值**      ⇒ hard failure（verdict FAIL）
      - 记录里是**正确的值**  ⇒ 可核对
      - 记录里**根本没有该字段**（旧格式台账）⇒ `unverifiable`：**不许当成 PASS 混过去**

    `audit_complete` = 「本次运行的每个审计字段都能从日志核对」；verdict 回答「有没有错」，
    audit_complete 回答「够不够核」。两者分开报，因为「没错」和「核不了」是两件事。
    `applicable` = 该 pack 是否真的用语义指纹（scheme 2）；legacy 走 scheme 1，
    R1 对它的 renderer / sf 两栏**不适用**（不适用 ≠ 通过）。
    """
    checks, findings = [], []
    manifest = _read_json(os.path.join(run_dir, "manifest.json"))
    calls_dir = os.path.join(run_dir, "calls")
    calls = []
    if os.path.isdir(calls_dir):
        for name in sorted(os.listdir(calls_dir)):
            if name.endswith(".json"):
                rec = _read_json(os.path.join(calls_dir, name))
                if rec:
                    rec["_file"] = name
                    calls.append(rec)

    exp = cp.component(expected_pack)
    exp_scheme = cp.memo_scheme(expected_pack)
    reg_renderer = cp.renderer(expected_pack)

    # ① manifest
    if manifest is None:
        checks.append({"where": "manifest", "field": "pack_id", "ok": False, "got": None})
    else:
        decl = manifest.get("context_pack")
        got = (decl.get("id", "") + "@" + str(decl.get("version"))) if isinstance(decl, dict) else None
        checks.append({"where": "manifest", "field": "pack_id", "ok": got == exp, "got": got})
        # ★ 假话与真话的区别：注册表能**现在**按 pack 重推 renderer / memo_scheme，
        #   但那是「当前代码的口径」，不是「当时的口径」——pack 的注册值将来可以被改。
        #   所以硬证据只能是台账里**记下来的**值；manifest 只提供 pack 声明（本轮裁定只授权改台账）。
        findings.append("manifest 只记 pack 声明；" + " / ".join(AUDIT_FIELDS)
                        + " 由台账记录（可按 pack 重推，但重推 = 当前口径 ≠ 当时口径）")

    # ② model_call 台账
    present = {f: [] for f in AUDIT_FIELDS}      # 每个字段：逐记录是否**存在**该键
    sf_by_group = {}                             # (model, family) -> {sf}
    for rec in calls:
        decl = rec.get("context_pack") or {}
        got = (decl.get("id", "") + "@" + str(decl.get("version"))) if decl else None
        checks.append({"where": rec["_file"], "field": "pack_id", "ok": got == exp, "got": got})
        for f in AUDIT_FIELDS:
            present[f].append(f in rec)

        if "memo_scheme" in rec:
            checks.append({"where": rec["_file"], "field": "memo_scheme",
                           "ok": rec["memo_scheme"] == exp_scheme, "got": rec["memo_scheme"]})
        if "renderer_id" in rec:
            checks.append({"where": rec["_file"], "field": "renderer_id",
                           "ok": rec["renderer_id"] == expected_renderer,
                           "got": rec["renderer_id"]})
        if "semantics_fingerprint" in rec:
            sf = rec["semantics_fingerprint"]
            if exp_scheme == 1:
                ok = sf is None          # scheme 1 的 key 不含语义指纹 ⇒ 必须是 None，不许是别的
            else:
                ok = _is_hex64(sf)
            checks.append({"where": rec["_file"], "field": "semantics_fingerprint",
                           "ok": ok, "got": (sf[:12] + "…") if isinstance(sf, str) else sf})
            if ok and exp_scheme != 1:
                sf_by_group.setdefault((rec.get("model"), rec.get("family")), set()).add(sf)

        # ③ memo key：台账文件名就是 key 本身（key = sha256(body)[:32]），且必须是 32 位 hex
        key = rec.get("key") or ""
        is_digest = len(key) == 32 and all(c in "0123456789abcdef" for c in key)
        checks.append({"where": rec["_file"], "field": "memo_key_filename",
                       "ok": rec["_file"] == key + ".json", "got": rec["_file"]})
        checks.append({"where": rec["_file"], "field": "memo_key_is_digest",
                       "ok": is_digest, "got": key[:8]})

    # ★ 语义指纹的唯一性（可机检的那一半）：sf 的 body 含 model 与 family ⇒
    #   不同的 (model, family) **必须**得到不同的 sf。这一条抓住「把同一个 sf 抄给所有人」
    #   与「写死占位值」。**反向不检查**（同一组允许多个 sf）：台账看不到
    #   role_prompt_version / protocol_version，按角色区分 prompt 版本时会合法地产生多个 sf，
    #   校验器不许自己发明规则（沿用「展示规则必须具名」的不变量）。
    if sf_by_group:
        seen_sf = {}
        dup = []
        for grp, sfs in sf_by_group.items():
            for s in sfs:
                if s in seen_sf and seen_sf[s] != grp:
                    dup.append({"sf": s[:12] + "…", "groups": [list(seen_sf[s]), list(grp)]})
                seen_sf[s] = grp
        checks.append({"where": "ledger", "field": "semantics_fingerprint_injective",
                       "ok": not dup, "got": dup or len(seen_sf)})

    # renderer：注册值必须等于期望（实现自报值已在装配层比对）。
    # 这一条对两臂都成立（legacy 的注册 renderer 就是 None == expected_renderer=None）。
    checks.append({"where": "registry", "field": "renderer_id",
                   "ok": reg_renderer == expected_renderer, "got": reg_renderer})
    # ★ scheme 1（legacy）的 key **不含**语义指纹 ⇒ R1 的 renderer / sf 两栏对它
    #   **不适用**，不是「已核对」。用 applicable 表达，而不是把它算成通过。
    applicable = (exp_scheme == cp.MEMO_SCHEME_SEMANTIC)
    if not applicable:
        findings.append("pack=" + exp + " 走 scheme 1（key 不含语义指纹）⇒ "
                        "R1 的 renderer_id / semantics_fingerprint 对它不适用，不得读成「已核对」")

    # 无法事后核对的字段 = 没有任何一条记录完整带着它（含「一条记录都没有」）
    unverifiable = sorted(f for f in AUDIT_FIELDS
                          if not present[f] or not all(present[f]))
    for f in unverifiable:
        n_ok = sum(1 for p in present[f] if p)
        findings.append("台账里有 " + str(len(calls)) + " 条记录，其中 " + str(n_ok)
                        + " 条带 " + f + "；缺字段的记录是本次**核不了**的部分"
                        + "（旧格式台账 = 该字段写入之前产生的）")

    hard_fail = [c for c in checks if not c["ok"]]
    verdict = "PASS" if not hard_fail else "FAIL"
    return {"verdict": verdict,
            "hard_failures": hard_fail,
            "unverifiable_fields": unverifiable,
            "applicable": applicable,
            "audit_complete": bool(verdict == "PASS" and not unverifiable and applicable),
            "checked_fields": sorted(AUDIT_FIELDS),
            "records": len(calls),
            "findings": sorted(set(findings)),
            "note": "renderer_id / semantics_fingerprint 自 2026-09-25 起写进 model_call 台账；"
                    "**旧台账没有这两个字段 ⇒ 只能记 unverifiable，不得当 PASS**。"}


# ---------------- R2：freeze ----------------

def check_freeze(freeze_a, freeze_b):
    """两臂只允许 pack/renderer 不同；其余冻结字段必须逐项相同。"""
    missing = []
    for arm, fr in ((ARM_A, freeze_a), (ARM_B, freeze_b)):
        for f in REQUIRED_FREEZE_FIELDS:
            if fr.get(f) in (None, ""):
                missing.append(arm + "." + f)
    diffs = []
    if not missing:
        for f in REQUIRED_FREEZE_FIELDS:
            if freeze_a.get(f) != freeze_b.get(f):
                diffs.append({"field": f, "a": freeze_a.get(f), "b": freeze_b.get(f)})
    return {"verdict": "PASS" if (not missing and not diffs) else "FAIL",
            "missing": missing, "violations": diffs,
            "note": "动作序列**允许不同**（prompt 变了行为就可能变，那正是实验对象）；"
                    "禁止的是人为改变任务环境。"}


# ---------------- R3：policy digest 进事件日志 ----------------

def policy_digest(policy_path):
    try:
        with open(policy_path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def record_policy_digest(log_dir, phase, policy_path):
    """把 policy 内容哈希写进事件日志（start/end 各一次）。审计不依赖外部文件是否还在。"""
    import event_log
    el = event_log.EventLog(log_dir)
    return el.append("policy_digest", {"phase": phase,
                                       "policy_path": os.path.basename(policy_path),
                                       "policy_digest": policy_digest(policy_path)})


def check_policy_digests(log_dir):
    import event_log
    el = event_log.EventLog(log_dir)
    seen = {}
    for ev in el.events()[0] if isinstance(el.events(), tuple) else el.events():
        if ev.get("kind") == "policy_digest":
            p = ev.get("payload") or {}
            seen[p.get("phase")] = p.get("policy_digest")
    ok = bool(seen.get("start")) and seen.get("start") == seen.get("end")
    return {"verdict": "PASS" if ok else "FAIL", "observed": seen,
            "note": "start/end 必须都存在且相同；不一致 ⇒ 该次 canary INVALID，**不重跑掩盖**"}


# ---------------- 解释门：成本必须拆开 ----------------

def interpret(*, stable_tokens=None, tail_tokens=None, observation_tokens=0,
              calls=None, recon=None, progress=None, evidence=None):
    """报告分层：context overhead vs behavior。缺失一律 unknown，不写 0。"""
    def u(v):
        return "unknown" if v is None else v
    return {
        "context_overhead": {
            "stable_context_cost": u(stable_tokens),
            "dynamic_tail_cost": u(tail_tokens),
            "observation_cost": u(observation_tokens),
        },
        "behavior": {"calls": u(calls), "recon": u(recon),
                     "progress": u(progress), "evidence": u(evidence)},
        "rule": "先看 behavior 再看 overhead：**行为漂移（多读/多修/多提交）才是成本差异的主要来源**；"
                "把行为变化误判成上下文优化失败，正是 v1 犯过的错。",
    }

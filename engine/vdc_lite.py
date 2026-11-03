"""VDC-Lite v1 —— 异构模型验证驱动收敛（架构已冻结，范围不扩大）。

链路：Planner -> 两个不同模型族的 Critic 独立审查 -> Objection Ledger
      -> Evidence Gate（程序决定证据是否合法并执行）-> 必要时 Verifier
      -> Planner 定向修订 -> 只重验受影响异议 -> LOCK_RESOLVED / LOCK_DISPUTED

三条硬约束（用户 2026-09-19 拍板）：
  1. 异构按【模型族】算，不按模型名算。两个 Critic 同族 -> 直接 ABORT，
     不许假装有异构。（GPT-A + GPT-B 不算；GLM-4.6 + GLM-5.3 也不算。）
  2. 模型可以【提议】证据，但程序决定证据是否合法、并由程序执行；
     evidence.kind = none 时，最终状态不允许叫 VERIFIED，最多 REVIEWED。
  3. 存在 blocking 级未解决异议时，不允许自动进入执行。
"""

import json
import gateway
import os
import re
import subprocess
import time
from urllib import error, request

ROOT = os.path.dirname(os.path.abspath(__file__))

# ---------- 异议状态 ----------
OBJ_OPEN = "OPEN"
OBJ_VALIDATED = "VALIDATED"
OBJ_REJECTED = "REJECTED"
OBJ_RESOLVED = "RESOLVED"
OBJ_CONFLICTED = "CONFLICTED"
OBJ_UNRESOLVED = "UNRESOLVED"
TERMINAL = (OBJ_REJECTED, OBJ_RESOLVED, OBJ_UNRESOLVED)
# UNRESOLVED 是终态（不再转移），但对 Lock 而言它仍然是「未解决」。
# 这两个集合必须分开，否则会把带未决异议的结果误判成 LOCK_RESOLVED。
NEEDS_ATTENTION = (OBJ_OPEN, OBJ_VALIDATED, OBJ_CONFLICTED, OBJ_UNRESOLVED)

# ---------- 证据等级与运行等级 ----------
EV_COMMAND = "command"
EV_RULE = "rule"
EV_NONE = "none"
GRADE_VERIFIED = "VERIFIED"
GRADE_REVIEWED = "REVIEWED"
GRADE_UNVERIFIABLE = "UNVERIFIABLE"

SYS_PLAN = "你是主方案设计者。直接给出完整、可执行、不含占位符的方案，不要客套。"
SYS_PLAN = SYS_PLAN + (
    "【执行环境事实】执行方（Worker）具备终端与文件工具，会真实读取/修改隔离 workspace 并运行测试；"
    "你只负责产出**可执行方案文本**。因此**禁止**出现"
    "「我没有终端/文件工具」「无法读取或修改 workspace」「无法验证测试」"
    "「当前会话没有提供可调用工具」等自我限制声明或对自身能力的免责说明；"
    "不要写免责条款，直接给出完整可执行方案。")
SYS_PLAN = SYS_PLAN + (
    "【退出码/异常契约一致性】若方案涉及命令行入口的退出码语义，必须**显式规定**"
    "如何把 argparse 的 SystemExit（如 --help 抛 SystemExit(0)、parser.error 抛 SystemExit(2)）"
    "转换为文档化的退出码（例如在入口捕获 SystemExit 并返回其 code），"
    "不得同时声称 `main(argv) -> int` 又依赖 argparse 直接退出而不说明该转换；"
    "方案必须自洽、可被机械核查。")
SYS_CRITIQUE = (
    "下面这份方案不是你写的。请只针对**可核查的具体缺陷**提出异议：事实错误、逻辑跳跃、"
    "遗漏的关键约束、自相矛盾。禁止风格偏好与泛泛而谈。"
    "每条异议是一个 JSON 对象，字段固定为："
    "{\"claim\":\"缺陷是什么、为什么它可核查\",\"affected_part\":\"缺陷在方案的哪一段\","
    "\"severity\":\"blocking|major|minor\","
    "\"evidence\":{\"kind\":\"rule|command|none\",\"target\":\"规则名或命令\"}}。"
    "claim 必须非空；severity 只允许 blocking / major / minor。"
    "证据只能三选一：{\"kind\":\"rule\",\"target\":规则名}、{\"kind\":\"command\",\"target\":命令}、"
    "{\"kind\":\"none\"}。只输出 JSON 数组；没有可核查的缺陷就输出 []。"
)
SYS_VERIFY = (
    "你是独立判定者。给你一条异议、被异议的方案片段，以及程序执行证据的原始结果。"
    "请只判断这条异议是否**成立且可核查**：如果程序执行证据的结果与异议的说法相反"
    "（例如异议声称某行为不正确，但命令的行为断言全部通过、exit_code=0），必须判 REJECTED。"
    "只输出 JSON："
    "{\"verdict\":\"VALIDATED|REJECTED\",\"reason\":\"一句话依据。\"}"
)
SYS_REPAIR = "有人对你的方案提出了下列异议。请只针对这些异议做定向修订，输出修订后的完整方案。"


def _rule_no_placeholder(scheme):
    bad = [m for m in ("TODO", "FIXME", "待补", "待定", "???") if m in scheme]
    return (len(bad) == 0), ("未发现占位符" if not bad else "发现占位符: " + ",".join(bad))


RULES = {"no_placeholder": _rule_no_placeholder}


def _ledger_snapshot(objs):
    """把异议账本压成可落盘的快照（只读，供 run_store 的 checkpoint 使用）。"""
    out = []
    for o in objs or []:
        er = o.get("evidence_result") or {}
        out.append({
            "objection_id": o.get("objection_id"),
            "severity": o.get("severity"),
            "raised_by": o.get("raised_by"),
            "raised_family": o.get("raised_family"),
            "status": o.get("status"),
            "evidence_kind": er.get("kind"),
            "evidence_executed": er.get("executed"),
            "evidence_passed": er.get("passed"),
            "evidence_output": str(er.get("output") or "")[:300],
            "repair_round": o.get("repair_round"),
            "claim": str(o.get("claim") or "")[:300],
        })
    return out


def _emit(on_event, kind, payload):
    """观察者钩子：只上报，不影响协商语义。

    但有一条例外：带 fatal = True 的异常（持久化失败）必须向上抛 ——
    否则会出现「状态继续走了、checkpoint 却没写成功」。
    原则：观察失败可吞，持久化失败必须阻止 step commit。
    """
    if on_event is None:
        return
    try:
        on_event(kind, payload)
    except Exception as e:
        if getattr(e, "fatal", False):
            raise
        return


def load_env(path=None):
    env = {}
    p = path or os.path.join(ROOT, ".env")
    with open(p, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def load_agents(cfg, env):
    out = {}
    for m in cfg["agents"]:
        base = env.get(m["base_url_ref"])
        key = env.get(m["key_ref"])
        if not base or not key:
            raise RuntimeError("agent " + m["agent_id"] + " 缺少环境变量 " + m["key_ref"])
        a = dict(m)
        a["base"] = base
        a["key"] = key
        out[m["agent_id"]] = a
    return out


def chat(agent, messages, temperature=0.3, max_tokens=4000, timeout=180, retries=10):
    _payload = {"model": agent["model"], "messages": messages,
                "temperature": temperature, "max_tokens": max_tokens, **(agent.get("request_dialect") or {})}
    # 部署方言适配：该中转的 deepseek 系默认把内容放进 reasoning_content，
    # 需显式关闭 thinking 才会产出 content（不改任何验收语义）。
    if str(agent.get("model", "")).startswith("deepseek"):
        _payload["thinking"] = {"type": "disabled"}
    # 唯一模型调用权威 = canonical gateway（由它决定 non-stream | stream transport）。
    _entry = {"base_url": agent.get("base", ""), "api_key": agent.get("key", ""),
              "model": agent.get("model"), "family": agent.get("family", "?"),
              "provider": agent.get("provider", agent.get("model_id", "?")),
              "request_dialect": dict(agent.get("request_dialect") or {})}
    # 部署方言适配：该中转的 deepseek 系默认把内容放进 reasoning_content，
    # 需显式关闭 thinking 才会产出 content（不改任何验收语义）。
    if str(agent.get("model", "")).startswith("deepseek"):
        _entry["request_dialect"].setdefault("thinking", {"type": "disabled"})
    _RETRY_KINDS = (getattr(gateway, "KIND_429_RATE", "429_rate"),
                    getattr(gateway, "KIND_5XX_UPSTREAM", "5xx_upstream"),
                    getattr(gateway, "KIND_TIMEOUT", "timeout"),
                    getattr(gateway, "KIND_EMPTY", "empty_content"),
                    getattr(gateway, "KIND_UNKNOWN", "unknown"))
    last = None
    for attempt in range(retries + 1):
        try:
            _env = gateway.call(_entry, messages, temperature=temperature,
                                max_tokens=max_tokens, timeout=timeout, retries=0)
            if _env.get("ok"):
                return collapse(_env.get("content") or ""), (_env.get("usage") or {})
            _err = _env.get("error") or {}
            _kind, _st = _err.get("kind"), _err.get("http_status")
            if (_st in (429, 502, 503) or _kind in _RETRY_KINDS) and attempt < retries:
                time.sleep(min(30, 4 * (2 ** attempt)))
                continue
            raise RuntimeError("%s: %s" % (_kind or "UNKNOWN", str(_err.get("message"))[:200]))
        except error.HTTPError as e:  # 兼容保留：gateway 通常已内部归一
            last = e
            if e.code in (429, 502, 503) and attempt < retries:
                time.sleep(min(30, 4 * (2 ** attempt)))
                continue
            raise
        except error.HTTPError as e:
            last = e
            if e.code in (429, 502, 503) and attempt < retries:
                time.sleep(min(30, 4 * (2 ** attempt)))
                continue
            raise
        except Exception as e:                          # noqa: BLE001
            # 网络瞬断（RemoteDisconnected / IncompleteRead / connection reset / timeout）
            # 也必须走同一条有界重试，否则一次瞬断就会让整轮 VDC 失败。
            last = e
            if attempt < retries:
                time.sleep(min(30, 4 * (2 ** attempt)))
                continue
            raise
    raise last


def raw_probe(agent, timeout=60):
    """诊断用：直接返回原始响应体，不做任何解析，用于定性失败原因。"""
    body = json.dumps({"model": agent["model"],
                       "messages": [{"role": "user", "content": "只输出 JSON：{\"ok\":true}"}],
                       "max_tokens": 32}).encode("utf-8")
    req = request.Request(agent["base"].rstrip("/") + "/chat/completions", data=body,
                          headers={"Content-Type": "application/json",
                                   "Authorization": "Bearer " + agent["key"]})
    try:
        with request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace")
    except error.HTTPError as e:
        return "HTTP " + str(e.code) + " " + e.read().decode("utf-8", "replace")


def collapse(text):
    if not text:
        return text
    seen = {}
    out = []
    for line in text.split(chr(10)):
        k = line.strip()
        if len(k) > 20:
            seen[k] = seen.get(k, 0) + 1
            if seen[k] > 1:
                out.append("[...输出退化：已截断重复段落...]")
                break
        out.append(line)
    return chr(10).join(out)


def _escape_raw_control_chars(s):
    """JSON 字符串字面量内部的**裸控制字符**无损转义。

    只修"外壳编码"，不改内容：字符序列逐字保留，仅把非法裸控制字符编码成合法转义。
    字符串之外的 JSON 结构字符原样不动 ⇒ 确定性、无歧义、可审计（lossless）。
    """
    out, in_str, esc = [], False, False
    for ch in s:
        if in_str:
            if esc:
                out.append(ch)
                esc = False
            elif ch == "\\":
                out.append(ch)
                esc = True
            elif ch == '"':
                out.append(ch)
                in_str = False
            elif ch == "\n":
                out.append("\\n")
            elif ch == "\r":
                out.append("\\r")
            elif ch == "\t":
                out.append("\\t")
            elif ord(ch) < 0x20:
                out.append("\\u%04x" % ord(ch))
            else:
                out.append(ch)
        else:
            if ch == '"':
                in_str = True
            out.append(ch)
    return "".join(out)


def parse_json(text):
    if not text:
        return None
    s = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(s)
    except Exception:
        pass
    m = re.search(r"\[.*\]|\{.*\}", s, re.S)
    cand = m.group(0) if m else None
    if cand is not None:
        try:
            return json.loads(cand)
        except Exception:
            pass
        # 无损编码修复：字符串内部裸控制字符 ⇒ 合法转义（模型常见外壳偏差）
        try:
            repaired = json.loads(_escape_raw_control_chars(cand))
            if isinstance(repaired, (dict, list)):
                return repaired
        except Exception:
            pass
    # 无损 envelope 修复：合法 JSON 之后跟残留尾巴（Extra data）⇒ 取**第一个完整 JSON 值**。
    # 只在文本以 '{' / '[' 开头（去空白后）时生效 ⇒ 散文/自然语言仍然 fail closed。
    stripped = s.lstrip()
    if stripped[:1] in ("{", "["):
        for probe in (stripped, _escape_raw_control_chars(stripped)):
            try:
                value, _end = json.JSONDecoder().raw_decode(probe)
                if isinstance(value, (dict, list)):
                    return value
            except Exception:
                continue
    return None


# ---------- Evidence Gate：模型提议，程序决定是否合法并执行 ----------

def evidence_check(ev, policy):
    """只判断证据【提案】是否合法，不判断它是否成立。返回 (ok, reason)。"""
    if not isinstance(ev, dict):
        return False, "evidence 不是对象"
    kind = ev.get("kind")
    if kind not in policy["allowed_kinds"]:
        return False, "kind 不在允许集: " + str(kind)
    if kind == EV_NONE:
        return True, ""
    target = str(ev.get("target", "")).strip()
    if not target:
        return False, "缺少 target"
    if kind == EV_COMMAND:
        for b in policy["command_denylist"]:
            if b in target:
                return False, "命令命中黑名单: " + b
        if not any(target.startswith(p) for p in policy["command_allow_prefix"]):
            return False, "命令不在允许前缀内"
        return True, ""
    if kind == EV_RULE:
        if target not in RULES:
            return False, "未知规则: " + target
        return True, ""
    return False, "未知 kind"


def evidence_execute(ev, scheme, policy):
    """程序执行证据，只回报原始结果，不解释含义（解释权归 Verifier）。"""
    kind = ev.get("kind")
    if kind == EV_NONE:
        return {"kind": EV_NONE, "executed": False, "passed": None,
                "output": "未提供机器可验证证据"}
    target = ev.get("target")
    if kind == EV_RULE:
        try:
            ok, out = RULES[target](scheme)
        except Exception as e:
            return {"kind": kind, "executed": False, "passed": None, "output": "规则异常: " + repr(e)}
        return {"kind": kind, "executed": True, "passed": bool(ok), "output": out}
    if kind == EV_COMMAND:
        # 命令证据必须在【当前方案】上执行才有意义，而命令文本本身不拼接方案内容
        # （避免把模型输出注入 shell）。做法：执行前把当前方案落盘到固定路径，
        # 由被允许的核查脚本自己去读。ROOT/_vdc_scheme.txt
        try:
            with open(os.path.join(ROOT, "_vdc_scheme.txt"), "w", encoding="utf-8") as fh:
                fh.write(scheme or "")
        except Exception as e:
            return {"kind": kind, "executed": False, "passed": None,
                    "output": "无法把当前方案落盘供命令核查: " + repr(e)}
    try:
        p = subprocess.run(target, shell=True, capture_output=True,
                           timeout=policy["command_timeout_s"])
        raw = (p.stdout + p.stderr).decode("utf-8", "replace")
        return {"kind": kind, "executed": True, "passed": p.returncode == 0,
                "exit_code": p.returncode, "output": raw[:1500]}
    except Exception as e:
        return {"kind": kind, "executed": False, "passed": None, "output": "执行失败: " + repr(e)}


# ---------- 计数与调用 ----------

def new_counter():
    return {"calls": 0, "tokens_in": 0, "tokens_out": 0, "per_agent": {}}


def _call(agent, messages, chat_fn, counter, temperature=0.3):
    txt, usage = chat_fn(agent, messages, temperature=temperature)
    counter["calls"] += 1
    u = usage or {}
    counter["tokens_in"] += int(u.get("prompt_tokens", 0) or 0)
    counter["tokens_out"] += int(u.get("completion_tokens", 0) or 0)
    pa = counter["per_agent"].setdefault(agent["agent_id"], {"calls": 0});
    pa["calls"] += 1
    return txt


def _norm_sev(v):
    v = str(v or "").strip().lower()
    return v if v in ("blocking", "major", "minor") else "major"


def critique_round(critics, task, scheme, chat_fn, counter, start_id=0, errors=None):
    objs = []
    n = start_id
    for c in critics:
        prompt = "任务：" + task + chr(10) + chr(10) + "待审方案：" + scheme
        try:
            txt = _call(c, [{"role": "system", "content": SYS_CRITIQUE},
                            {"role": "user", "content": prompt}], chat_fn, counter)
        except Exception as e:
            if errors is not None:
                errors.append({"agent_id": c["agent_id"], "error": str(e)[:200]})
            continue
        data = parse_json(txt)
        cnt = 0
        if isinstance(data, list):
            for it in data:
                if not isinstance(it, dict):
                    continue
                n += 1
                cnt += 1
                claim = str(it.get("claim") or it.get("issue") or it.get("problem")
                            or it.get("description") or it.get("objection") or "").strip()
                if not claim:
                    claim = json.dumps(it, ensure_ascii=False)
                objs.append({
                    "objection_id": "O-" + str(n).zfill(4),
                    "raised_by": c["agent_id"],
                    "raised_family": c["family"],
                    "claim": claim[:800],
                    "affected_part": str(it.get("affected_part") or "")[:300],
                    "severity": _norm_sev(it.get("severity")),
                    "evidence": it.get("evidence") if isinstance(it.get("evidence"), dict)
                                else {"kind": EV_NONE},
                    "status": OBJ_OPEN,
                    "verdicts": [],
                    "evidence_eligible": None,
                    "evidence_result": None,
                    "reason": "",
                    "repair_round": 0,
                })
    return objs, n


def _judge(obj, scheme, task, verifier, chat_fn, counter):
    prompt = ("任务：" + task + chr(10) + chr(10)
              + "被异议的方案：" + scheme + chr(10) + chr(10)
              + "异议：" + obj["claim"] + chr(10) + chr(10)
              + "程序执行证据的原始结果："
              + json.dumps(obj["evidence_result"], ensure_ascii=False))
    txt = _call(verifier, [{"role": "system", "content": SYS_VERIFY},
                           {"role": "user", "content": prompt}], chat_fn, counter, temperature=0.0)
    data = parse_json(txt) or {}
    v = str(data.get("verdict", "REJECTED")).upper()
    return {"by": verifier["agent_id"], "family": verifier["family"],
            "verdict": OBJ_VALIDATED if v.startswith("VALIDAT") else OBJ_REJECTED,
            "reason": str(data.get("reason", ""))[:300]}


def _tally(vs):
    c = {}
    for v in vs:
        c[v["verdict"]] = c.get(v["verdict"], 0) + 1
    for k, n in c.items():
        if n * 2 > len(vs):
            return k
    return None


def verify_objection(obj, scheme, task, verifiers, chat_fn, counter, policy):
    """先过 Evidence Gate，再判定；blocking 级用双判定者。"""
    ok, why = evidence_check(obj["evidence"], policy)
    obj["evidence_eligible"] = ok
    ev = obj["evidence"]
    if not ok:
        obj["reason"] = "证据提案不合法（" + why + "）→ 降级为无机器证据；"
        ev = {"kind": EV_NONE}
    obj["evidence_result"] = evidence_execute(ev, scheme, policy)

    pool = [v for v in verifiers if v["agent_id"] != obj["raised_by"]]
    if not pool:
        obj["status"] = OBJ_UNRESOLVED
        obj["reason"] += "无独立判定者可用";
        return obj

    if obj["severity"] == "blocking" and len(pool) >= 2:
        obj["verdicts"] = [_judge(obj, scheme, task, pool[0], chat_fn, counter),
                           _judge(obj, scheme, task, pool[1], chat_fn, counter)]
        t = _tally(obj["verdicts"])
        if t:
            obj["status"] = t
            obj["reason"] += "双判定一致: " + t;
        else:
            obj["status"] = OBJ_CONFLICTED
            obj["reason"] += "双判定相左";
            rest = pool[2:]
            if rest and policy["max_escalation"] >= 1:
                third = _judge(obj, scheme, task, rest[0], chat_fn, counter)
                obj["verdicts"].append(third)
                t2 = _tally(obj["verdicts"])
                if t2:
                    obj["status"] = t2
                    obj["reason"] += " → 升级第 3 判定者后取多数: " + t2;
                else:
                    obj["status"] = OBJ_UNRESOLVED
                    obj["reason"] += " → 三判仍不唯一";
            else:
                obj["status"] = OBJ_UNRESOLVED
                obj["reason"] += " → 无升级预算";
        return obj

    j = _judge(obj, scheme, task, pool[0], chat_fn, counter)
    obj["verdicts"] = [j]
    obj["status"] = j["verdict"]
    obj["reason"] += j["reason"]
    return obj


def _unresolved_payload(o):
    return {
        "objection_id": o["objection_id"],
        "severity": o["severity"],
        "raised_by": o["raised_by"],
        "raised_family": o["raised_family"],
        "claim": o["claim"],
        "evidence_proposed": o["evidence"],
        "evidence_eligible": o["evidence_eligible"],
        "evidence_result": o["evidence_result"],
        "verdicts": o["verdicts"],
        "repair_rounds_done": o["repair_round"],
        "why_unresolved": o["reason"],
        "affected_part": o.get("affected_part") or o["claim"],
    }


def run_vdc(task, cfg, agents, chat_fn=chat, log=print, on_event=None):
    policy = cfg["policy"]
    counter = new_counter()
    planner = agents[cfg["planner"]]
    critics = [agents[i] for i in cfg["critics"]]
    verifiers = [agents[i] for i in cfg["verifiers"]]

    if not critics:
        return {"state": "ABORTED", "reason": "critics 至少需要 1 个"}
    cfams = [c["family"] for c in critics]
    if len(set(cfams)) != len(cfams):
        return {"state": "ABORTED",
                "reason": ("Critic 之间存在同族（" + ",".join(cfams)
                           + "），异构性不成立；拒绝假装有异构")}
    # 注意：Planner 与 Critic 的族隔离由 team_builder 负责，此处不重复实施。

    log("== 1. Planner ==")
    scheme = _call(planner, [{"role": "system", "content": SYS_PLAN},
                             {"role": "user", "content": task}], chat_fn, counter, temperature=0.4)
    _emit(on_event, "planner_done", {"scheme": scheme})

    log("== 2. Critics（互相独立、互不可见）==")
    crit_errors = []
    objs, _ = critique_round(critics, task, scheme, chat_fn, counter, errors=crit_errors)
    if crit_errors:
        return {"state": "ABORTED",
                "reason": "有 Critic 调用失败，无法构成异构双审（拒绝假装有异构）",
                "critic_errors": crit_errors}
    log("   共 " + str(len(objs)) + " 条异议")
    _emit(on_event, "critics_done", {"objections": _ledger_snapshot(objs),
                                     "critic_errors": crit_errors})

    log("== 3. Evidence Gate + 判定 ==")
    for o in objs:
        verify_objection(o, scheme, task, verifiers, chat_fn, counter, policy)
        log("   " + o["objection_id"] + " [" + o["severity"] + "] "
            + o["raised_by"] + " -> " + o["status"])
    _emit(on_event, "evidence_done", {"objections": _ledger_snapshot(objs)})

    round_no = 0
    while True:
        pending = [o for o in objs if o["status"] == OBJ_VALIDATED]
        if not pending:
            break
        if round_no >= policy["max_repair_rounds"]:
            for o in pending:
                o["status"] = OBJ_UNRESOLVED
                o["reason"] += (" | 已达 max_repair_rounds="
                                + str(policy["max_repair_rounds"]) + " 仍未修好")
            break
        round_no += 1
        log("== 4. 第 " + str(round_no) + " 轮定向修订（只回应 " + str(len(pending)) + " 条）==")
        claims = chr(10).join("- [" + o["severity"] + "] " + o["claim"] for o in pending)
        prompt = ("任务：" + task + chr(10) + chr(10) + "你原来的方案：" + scheme
                  + chr(10) + chr(10) + "必须回应的异议：" + chr(10) + claims)
        scheme = _call(planner, [{"role": "system", "content": SYS_REPAIR},
                                 {"role": "user", "content": prompt}], chat_fn, counter, temperature=0.3)
        for o in pending:
            o["repair_round"] = round_no
            verify_objection(o, scheme, task, verifiers, chat_fn, counter, policy)
            if o["status"] == OBJ_REJECTED:
                o["status"] = OBJ_RESOLVED
                o["reason"] = "修订后原缺陷不再成立；" + o["reason"]
            log("   重验 " + o["objection_id"] + " -> " + o["status"])
        _emit(on_event, "repair_done", {"round": round_no,
                                        "objections": _ledger_snapshot(objs)})

    unresolved = [o for o in objs if o["status"] in NEEDS_ATTENTION]
    state = "LOCK_DISPUTED" if unresolved else "LOCK_RESOLVED"

    if unresolved:
        grade = GRADE_UNVERIFIABLE
    elif not objs:
        grade = GRADE_REVIEWED
    elif all(((o.get("evidence_result") or {}).get("kind") != EV_NONE
             and (o.get("evidence_result") or {}).get("executed") for o in objs)):
        grade = GRADE_VERIFIED
    else:
        grade = GRADE_REVIEWED

    blocking_unresolved = [o for o in unresolved if o["severity"] == "blocking"]

    _emit(on_event, "lock", {"state": state, "verification_grade": grade,
                             "execution_allowed": len(blocking_unresolved) == 0,
                             "objections": _ledger_snapshot(objs)})

    return {
        "state": state,
        "verification_grade": grade,
        "verification_note": ("evidence.kind = none 的异议永远不能称为 VERIFIED，"
                              + "最高只能到 REVIEWED"),
        "execution_allowed": len(blocking_unresolved) == 0,
        "execution_note": ("存在 blocking 级未解决异议，禁止自动进入执行"
                           if blocking_unresolved else "无 blocking 级未解决异议"),
        "final_scheme": scheme,
        "objections_total": len(objs),
        "objections_resolved": len([o for o in objs if o["status"] == OBJ_RESOLVED]),
        "objections_rejected": len([o for o in objs if o["status"] == OBJ_REJECTED]),
        "unresolved_objections": [_unresolved_payload(o) for o in unresolved],
        "ledger": objs,
        "cost": {"calls": counter["calls"],
                 "tokens_in": counter["tokens_in"],
                 "tokens_out": counter["tokens_out"],
                 "per_agent": counter["per_agent"]},
        "critics": [{"agent_id": c["agent_id"], "family": c["family"]} for c in critics],
    }


def main():
    import argparse
    ap = argparse.ArgumentParser(description="VDC-Lite v1（架构已冻结）")
    ap.add_argument("--task-file", required=True)
    ap.add_argument("--config", default="vdc_config.json")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    with open(os.path.join(ROOT, args.config), "r", encoding="utf-8") as f:
        cfg = json.load(f)
    agents = load_agents(cfg, load_env())
    with open(args.task_file, "r", encoding="utf-8") as f:
        task = f.read().strip()

    res = run_vdc(task, cfg, agents)

    print("");
    print("=" * 68)
    print("状态=" + res["state"] + "  证据等级=" + res["verification_grade"]
          + "  允许执行=" + str(res["execution_allowed"]))
    print("调用 " + str(res["cost"]["calls"]) + " 次  tokens in/out = "
          + str(res["cost"]["tokens_in"]) + "/" + str(res["cost"]["tokens_out"]))
    if res["unresolved_objections"]:
        print("未解决异议：" + str(len(res["unresolved_objections"])) + " 条")
        for u in res["unresolved_objections"]:
            print("  " + u["objection_id"] + " [" + u["severity"] + "] " + u["claim"][:90])
    print("=" * 68)
    print(res["final_scheme"] if res["state"] != "ABORTED" else res["reason"])

    if args.out:
        with open(os.path.join(ROOT, args.out), "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
        print("");
        print("结果已写入 " + args.out)


if __name__ == "__main__":
    main()

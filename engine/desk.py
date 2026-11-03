"""CoBid-Desk —— 多模型互查工作台（自用版）。

流程 = VDR 可验证异议闭环，把「规则校验器」换成「独立第三方模型复验」：
  1) 各 agent 独立作答
  2) 各 agent 对匿名化的「别人的答案」提异议
  3) 由既非异议方、也非被异议方的第三方 agent 复验 -> VALIDATED / REJECTED
  4) VALIDATED 的异议交回原作答者修正
  5) 输出终稿 + 异议台账

边界（OH-CoBid A3 的结论，不是新发现）：没有客观真值时，复验者只能买到
「诚实」（能否发现没改对），买不到「正确」（能否改对）。
"""

import argparse
import json
import os
import re
import time
from urllib import error, request

ROOT = os.path.dirname(os.path.abspath(__file__))

SYS_ANSWER = "你是严谨的分析者。直接给出你的完整答案，不要客套，不要复述问题。"

SYS_CRITIQUE = (
    "上面的方案不是你写的。请只针对**可核查的具体缺陷**提出异议：事实错误、逻辑跳跃、"
    "遗漏的关键约束、自相矛盾。禁止提风格偏好或泛泛的'可以更详细'。"
    "每条异议必须指出它针对哪个方案编号，并给出具体的判断依据。"
    "若某方案确实没有可核查的缺陷，就不要硬提。"
    "只输出 JSON 数组，元素形如 "
    '{"target":"方案1","claim":"具体缺陷与依据","severity":"high|medium|low"}'
    "；没有任何异议就输出 []。"
)

SYS_REPAIR = (
    "有人对你的答案提出了下面的异议，并已被独立第三方判定为成立。"
    "请据此修正你的答案，只输出修正后的完整答案。"
)


def load_env():
    env = {}
    with open(os.path.join(ROOT, ".env"), "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def load_agents(only=None):
    with open(os.path.join(ROOT, "config.json"), "r", encoding="utf-8") as f:
        cfg = json.load(f)
    env = load_env()
    out = []
    for a in cfg["agents"]:
        if a.get("enabled", True) is False:
            continue
        if only and a["name"] not in only:
            continue
        base = env.get(a["env_prefix"] + "_BASE_URL")
        key = env.get(a["env_prefix"] + "_API_KEY")
        if not base or not key:
            print("[skip] " + a["name"] + " 缺少环境变量 " + a["env_prefix"])
            continue
        out.append({"name": a["name"], "base": base, "key": key, "model": a["model"]})
    return out


def chat(agent, messages, temperature=0.7, max_tokens=1500, timeout=180):
    body = json.dumps({"model": agent["model"], "messages": messages,
                       "temperature": temperature, "max_tokens": max_tokens}).encode("utf-8")
    req = request.Request(
        agent["base"].rstrip("/") + "/chat/completions", data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + agent["key"]})
    last = None
    for attempt in range(3):
        try:
            with request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            return collapse(data["choices"][0]["message"]["content"]), data.get("usage", {})
        except error.HTTPError as e:
            last = e
            if e.code in (429, 502, 503) and attempt < 2:
                wait = 4 * (attempt + 1)
                print("      [限流/网关] " + str(e.code) + "，等待 " + str(wait) + "s 重试")
                time.sleep(wait)
                continue
            raise
    raise last


def collapse(text):
    """模型退化时会整段复读。检测到重复段落就截断，避免污染台账与终稿。"""
    if not text:
        return text
    seen = {}
    out = []
    for line in text.split("\n"):
        key = line.strip()
        if len(key) > 20:
            seen[key] = seen.get(key, 0) + 1
            if seen[key] > 1:
                out.append("[...输出退化：已截断重复段落...]")
                break
        out.append(line)
    return "\n".join(out)


def parse_json(text):
    if not text:
        return None
    s = text.strip()
    s = re.sub(r"^```(?:json)?|```$", "", s, flags=re.M).strip()
    try:
        return json.loads(s)
    except Exception:
        pass
    m = re.search(r"\[.*\]|\{.*\}", s, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def ask_all(agents, question):
    ans = {}
    for a in agents:
        try:
            txt, usage = chat(a, [{"role": "system", "content": SYS_ANSWER},
                                  {"role": "user", "content": question}])
            ans[a["name"]] = {"text": txt, "usage": usage, "by": a["name"]}
            print("  [答] " + a["name"] + " ok")
        except Exception as e:
            ans[a["name"]] = {"text": None, "error": str(e), "by": a["name"]}
            print("  [答] " + a["name"] + " 失败: " + str(e)[:120])
    return ans


def collect_objections(agents, question, answers):
    objs = []
    live = [n for n in answers if answers[n]["text"]]
    for a in agents:
        others = [n for n in live if n != a["name"]]
        if not others:
            continue
        mapping = {}
        blocks = []
        for i, n in enumerate(others, 1):
            label = "方案" + str(i)
            mapping[label] = n
            blocks.append("【" + label + "】\n" + answers[n]["text"][:4000])
        prompt = ("问题：\n" + question + "\n\n他人方案：\n\n" + "\n\n".join(blocks))
        try:
            txt, _ = chat(a, [{"role": "system", "content": SYS_CRITIQUE},
                              {"role": "user", "content": prompt}], temperature=0.3)
        except Exception as e:
            print("  [异议] " + a["name"] + " 失败: " + str(e)[:100])
            continue
        data = parse_json(txt)
        n_new = 0
        if isinstance(data, list):
            for it in data:
                if not isinstance(it, dict):
                    continue
                tgt = mapping.get(str(it.get("target", "")).strip(), None)
                if not tgt:
                    continue
                objs.append({"by": a["name"], "target": tgt,
                             "claim": str(it.get("claim", ""))[:800],
                             "severity": str(it.get("severity", "medium")),
                             "status": "OPEN", "reason": ""})
                n_new += 1
        print("  [异议] " + a["name"] + " 提出 " + str(n_new) + " 条")
    return objs


def verify(agents, question, answers, o):
    pool = [a for a in agents if a["name"] != o["by"] and a["name"] != o["target"]
              and answers.get(a["name"], {}).get("text")]
    if not pool:
        o["status"] = "DISPUTED"
        o["reason"] = "无独立第三方可复验"
        return o
    j = pool[0]
    prompt = ("问题：\n" + question + "\n\n被异议的答案\n【" + o["target"] + "】:\n"
              + answers[o["target"]]["text"][:4000]
              + "\n\n提出的异议：\n" + o["claim"]
              + "\n\n请只判断这条异议是否**成立且可核查**。"
              + "只输出 JSON："
              + '{"verdict":"VALIDATED|REJECTED","reason":"一句话依据"}'
              + "。若无法判断，用 REJECTED 并说明无法核查。")
    try:
        txt, _ = chat(j, [{"role": "user", "content": prompt}], temperature=0.0)
        data = parse_json(txt) or {}
        v = str(data.get("verdict", "REJECTED")).upper()
        o["status"] = "VALIDATED" if "VALIDAT" in v else "REJECTED"
        o["reason"] = str(data.get("reason", ""))[:300]
        o["judge"] = j["name"]
    except Exception as e:
        o["status"] = "DISPUTED"
        o["reason"] = "复验调用失败: " + str(e)[:100]
    return o


def repair(agents, question, answers, objs):
    by_target = {}
    for o in objs:
        if o["status"] == "VALIDATED":
            by_target.setdefault(o["target"], []).append(o)
    for name, items in by_target.items():
        a = next((x for x in agents if x["name"] == name), None)
        if not a or not answers.get(name, {}).get("text"):
            continue
        claims = "\n".join("- " + it["claim"] for it in items)
        prompt = ("原问题：\n" + question + "\n\n你原来的答案：\n" + answers[name]["text"][:4000]
                  + "\n\n你受到的异议：\n" + claims)
        try:
            txt, _ = chat(a, [{"role": "system", "content": SYS_REPAIR},
                              {"role": "user", "content": prompt}], temperature=0.3)
            answers[name]["text"] = txt
            answers[name]["revised"] = True
            print("  [修正] " + name + " 已按 " + str(len(items)) + " 条异议修正")
        except Exception as e:
            print("  [修正] " + name + " 失败: " + str(e)[:100])
    return answers


def pick_final(answers, objs):
    live = [n for n in answers if answers[n]["text"]]
    if not live:
        return None
    score = {n: 0 for n in live}
    for o in objs:
        if o["status"] == "VALIDATED" and o["target"] in score:
            score[o["target"]] += {"high": 3, "medium": 2, "low": 1}.get(o["severity"], 2)
    return sorted(live, key=lambda n: (score[n], -len(answers[n]["text"])))[0], score


def main():
    ap = argparse.ArgumentParser(description="多模型互查工作台")
    ap.add_argument("--q-file", default="", help="问题文本文件（UTF-8）")
    ap.add_argument("--agents", default="", help="逗号分隔；留空=全部启用")
    ap.add_argument("--list", action="store_true", help="只列出可用 agent")
    args = ap.parse_args()

    only = [x.strip() for x in args.agents.split(",") if x.strip()] or None
    agents = load_agents(only)
    if args.list:
        for a in agents:
            print(a["name"] + "  <-  " + a["model"] + "  @ " + a["base"]);
        return
    if len(agents) < 2:
        print("至少需要 2 个可用 agent，当前 " + str(len(agents)));
        return

    if not args.q_file:
        print("需要 --q-file 指定问题文件")
        return
    with open(args.q_file, "r", encoding="utf-8") as f:
        question = f.read().strip()

    print("== 参战模型 ==");
    for a in agents:
        print("  " + a["name"] + " (" + a["model"] + ")");

    print("\n== 1. 各自作答 ==")
    answers = ask_all(agents, question)

    print("\n== 2. 互相提异议 ==")
    objs = collect_objections(agents, question, answers)

    print("\n== 3. 第三方复验 ==")
    for o in objs:
        verify(agents, question, answers, o)
        print("  " + o["status"] + "  " + o["by"] + " -> " + o["target"] + "  " + o["claim"][:70])

    print("\n== 4. 按成立异议修正 ==")
    if any(o["status"] == "VALIDATED" for o in objs):
        answers = repair(agents, question, answers, objs)
    else:
        print("  无 VALIDATED 异议，无需修正")

    res = pick_final(answers, objs)
    final, score = res if res else (None, {})

    print("\n" + "=" * 68)
    print("== 终稿（来自 " + str(final) + "，未解决异议权重 " + str(score.get(final)) + "）==")
    print("=" * 68)
    print(answers[final]["text"] if final else "(无可用答案)")

    print("\n" + "=" * 68)
    print("== 异议台账 ==")
    if not objs:
        print("  本轮无人提出异议")
    for o in objs:
        print("  [" + o["status"] + "/" + o["severity"] + "] " + o["by"] + " 对 " + o["target"]
              + "：" + o["claim"][:200])
        print("      复验：" + str(o.get("judge", "-")) + " | " + o["reason"][:200])

    print("\n== 全部答案 ==")
    for n in answers:
        t = answers[n]["text"]
        print("  - " + n + ("（已修正）" if answers[n].get("revised") else "")
              + "：" + (t[:90].replace("\n", " ") if t else "失败"))


if __name__ == "__main__":
    main()

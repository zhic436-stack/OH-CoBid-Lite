"""离线单测：用 mock 替换真实网络调用，固化 VDR 流程的确定性逻辑。

动机：2026-09-19 实测 灵域 与 智谱 两家均返回 429/502，真实链路暂不可用。
按既定原则「不反复死磕外部平台」，改为用 mock 把逻辑正确性固定下来。
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import desk


def make_agents():
    return [
        {"name": "A", "base": "http://x", "key": "k", "model": "mA"},
        {"name": "B", "base": "http://x", "key": "k", "model": "mB"},
        {"name": "C", "base": "http://x", "key": "k", "model": "mC"},
    ]


def install_fake():
    calls = []

    def fake(agent, messages, **kw):
        sysmsg = messages[0]["content"] if messages and messages[0].get("role") == "system" else ""
        user = messages[-1]["content"]
        calls.append(agent["name"])
        if sysmsg == desk.SYS_ANSWER:
            return agent["name"] + " 的原始答案", {}
        if sysmsg == desk.SYS_REPAIR:
            return agent["name"] + " 的修正版答案", {}
        if sysmsg == desk.SYS_CRITIQUE:
            if agent["name"] == "C":
                return json.dumps([{"target": "方案1", "claim": "B 算错了", "severity": "high"}],
                                  ensure_ascii=False), {}
            return "[]", {}
        return json.dumps({"verdict": "VALIDATED", "reason": "复算成立"}, ensure_ascii=False), {}

    desk.chat = fake
    return calls


def test_parse_json():
    assert desk.parse_json('{"verdict":"VALIDATED"}')["verdict"] == "VALIDATED"
    assert desk.parse_json("```json\n[{\"a\":1}]\n```")[0]["a"] == 1
    assert desk.parse_json("废话 {\"verdict\": \"REJECTED\"} 收尾")["verdict"] == "REJECTED"
    assert desk.parse_json("没有 JSON") is None


def test_collapse_kills_repetition():
    line = "这是一句足够长、会被重复检测到的退化文本示例内容"
    out = desk.collapse("\n".join([line] * 5))
    assert "已截断" in out
    assert out.count(line) == 1
    assert desk.collapse("") == ""


def test_ask_all_uses_every_agent():
    calls = install_fake()
    agents = make_agents()
    ans = desk.ask_all(agents, "Q")
    assert set(ans.keys()) == {"A", "B", "C"}
    assert all(ans[n]["text"] for n in ans)
    assert sorted(calls) == ["A", "B", "C"]


def test_objection_target_maps_back():
    install_fake()
    agents = make_agents()
    answers = {"A": {"text": "a", "by": "A"}, "B": {"text": "b", "by": "B"}, "C": {"text": "c", "by": "C"}}
    objs = desk.collect_objections(agents, "Q", answers)
    assert objs, "应当收集到异议"
    assert objs[0]["by"] == "C"
    assert objs[0]["target"] == "A"
    assert objs[0]["status"] == "OPEN"
    assert objs[0]["claim"] == "B 算错了"


def test_verify_repair_and_pick():
    install_fake()
    agents = make_agents()
    answers = {"A": {"text": "a", "by": "A"}, "B": {"text": "b", "by": "B"}, "C": {"text": "c", "by": "C"}}
    objs = desk.collect_objections(agents, "Q", answers)
    for o in objs:
        desk.verify(agents, "Q", answers, o)
    assert all(o["status"] == "VALIDATED" for o in objs)
    for o in objs:
        assert o["judge"] not in (o["by"], o["target"]), "复验者必须是独立第三方"
    answers = desk.repair(agents, "Q", answers, objs)
    assert answers["A"].get("revised") is True
    assert "修正版" in answers["A"]["text"]
    final, score = desk.pick_final(answers, objs)
    assert score["A"] == 3, "high 异议权重应为 3"
    assert final in ("B", "C"), "应选未解决异议权重更低的答案"


def test_no_third_party_marks_disputed():
    agents = [
        {"name": "A", "base": "http://x", "key": "k", "model": "m"},
        {"name": "B", "base": "http://x", "key": "k", "model": "m"},
    ]
    o = {"by": "A", "target": "B", "claim": "x", "severity": "high", "status": "OPEN", "reason": ""}
    desk.verify(agents, "Q", {"A": {"text": "a"}, "B": {"text": "b"}}, o)
    assert o["status"] == "DISPUTED"
    assert "无独立第三方" in o["reason"]


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    ok = 0
    for fn in fns:
        try:
            fn()
            print("PASS  " + fn.__name__)
            ok += 1
        except Exception as e:
            import traceback
            print("FAIL  " + fn.__name__ + " :: " + repr(e))
            traceback.print_exc()
    print(str(ok) + "/" + str(len(fns)) + " passed")
    sys.exit(0 if ok == len(fns) else 1)

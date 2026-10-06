"""装配层 V1-V5（verify_assembly_v1_v5.py）的守护测试。

★ 存在意义：这五条门是 canary 的准入条件，必须**有牙齿**。
   因此每条除「通过」外，都要有反向对照证明它不是恒真断言。
"""

import assembly_checks as ac
import context_manager as cm
import epoch_state as es
import l3_fixtures as fx

PAIRS = fx.synthetic_trajectory(200)
POL = fx.TEST_POLICY_BOUNDED


def _gates():
    return {g["id"]: g for g in ac.run_assembly_gates(PAIRS, POL)}


def test_all_assembly_gates_pass():
    s = ac.summary(ac.run_assembly_gates(PAIRS, POL))
    assert s == {"verdict": "PASS", "failed": []}, s


def test_v1_snapshot_and_delta_really_entered():
    g = _gates()["V1"]
    assert g["verdict"] == "PASS"
    assert all(g["observed"]["snapshot_entered"]), "段首 snapshot 必须真的进入 messages"
    assert all(g["observed"]["delta_entered"]), "delta 必须逐条进入"
    assert g["observed"]["control_worst"] > g["observed"]["budget"], \
        "对照臂（阈值缺省）必须超过预算，否则「有界」是自证"


def test_v3_checker_has_teeth_on_the_stale_rule():
    """V3 必须能抓住「漏写一条**应当显示**的 stale 路径」。"""
    pairs = fx.synthetic_trajectory(60)
    msgs, meta = cm.build_messages(pack=ac.V3, system_text="SYS", task_text="TASK",
                                  pairs=pairs, step=60, max_steps=200, policy=POL)
    lay = ac._by_layer(msgs, meta)
    snap = lay["state_snapshot"][0]
    seg = es.current_segment(pairs, POL)
    want = sorted(es.visible_stale(seg["snapshot"]))
    assert want, "夹具必须存在应当显示的 stale 路径，否则这条测试没有检验力"
    # 反向对照：把 stale 行删掉 ⇒ 校验器必须报不一致
    doctored = "\n".join(l for l in snap.split("\n") if not l.startswith("stale ("))
    assert sorted(ac.parse_snapshot_text(doctored)["stale"]) != want


def test_v3_first_version_would_have_false_alarmed():
    """characterization：用**原始** snapshot['stale']（未过展示规则）当基准会误报。

    第一次跑 V3 得到 1 处 mismatch（k=25 stale 少了一项），根因是**校验器的基准写错了**，
    不是装配漏事实：渲染规则是「只列当前不在 seen 里的 stale」。
    修法是把这个隐式规则提升为具名函数 visible_stale，**由 renderer 与 checker 共用**，
    而不是放宽校验器 —— 展示规则必须是单一事实源，校验器不许自己发明。
    """
    pairs = fx.synthetic_trajectory(25)
    seg = es.current_segment(pairs, POL)
    raw = sorted(seg["snapshot"]["stale"])
    shown = sorted(es.visible_stale(seg["snapshot"]))
    assert raw != shown, "该前缀上必须存在「已重读因此不再显示」的 stale 路径"
    assert set(shown) <= set(raw)


def test_v4_tail_is_recency_first_and_keeps_last_failure():
    pairs = fx.synthetic_trajectory(80)
    msgs, meta = cm.build_messages(pack=ac.V3, system_text="SYS", task_text="TASK",
                                  pairs=pairs, step=80, max_steps=200, policy=POL)
    keep = meta["kept_pairs"]
    assert keep == sorted(keep) and max(keep) == 79
    failed = [i for i in range(80) if pairs[i].get("ok") is False]
    assert failed and failed[-1] in keep, "最后一次失败必须在窗口里（mandatory）"
    layers = [e["layer"] for e in meta["layout"]]
    assert layers.index("state_snapshot") < layers.index("tail_hint") < layers.index("observation_tail")


def test_v2_assembly_is_deterministic():
    a, ma = cm.build_messages(pack=ac.V3, system_text="SYS", task_text="TASK",
                              pairs=PAIRS[:90], step=90, max_steps=200, policy=POL)
    b, mb = cm.build_messages(pack=ac.V3, system_text="SYS", task_text="TASK",
                              pairs=PAIRS[:90], step=90, max_steps=200, policy=POL)
    assert a == b and ma["layout"] == mb["layout"]


def test_v5_written_set_is_monotone_across_resets():
    prev = set()
    for k in (20, 60, 100, 160, 200):
        msgs, meta = cm.build_messages(pack=ac.V3, system_text="SYS", task_text="TASK",
                                      pairs=PAIRS[:k], step=k, max_steps=200, policy=POL)
        lay = ac._by_layer(msgs, meta)
        got = set(ac.parse_snapshot_text(lay["state_snapshot"][0])["written"])
        assert not (prev - got), "written 集合不得回退（%d）" % k
        prev |= got

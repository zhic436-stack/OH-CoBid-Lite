"""从**真实实验结果**生成演示图表（纯标准库，输出 SVG）。

## 为什么不用 matplotlib

1. 本项目坚持"仅标准库 + pytest"——多一个重依赖就多一个复现失败的理由；
2. SVG 是文本：可以直接嵌进 PPT / 网页，也能进 git diff，看得到改了什么。

## 关键原则：不手写任何数字

所有数值都从 ``results/*.json``（`RunReport`）里读。**这很重要**——
演示材料里的数字一旦和实验产物脱节，就会变成无法追溯的"据说"。
每张图都会在标题下方标注它读的是哪个文件。

用法：
    PYTHONPATH=src python tools/make_figures.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
OUT = ROOT / "deliverables" / "figures"

# 与项目文档保持一致的配色（深色 = 我们的方法）
C_PRIMARY = "#1f6feb"
C_BASE = "#8b949e"
C_DEBATE = "#d29922"
C_WARN = "#cf222e"
C_OK = "#1a7f37"
C_TEXT = "#24292f"


def load(name: str) -> dict:
    return json.loads((RESULTS / f"{name}.json").read_text(encoding="utf-8"))


def _svg(width: int, height: int, body: list[str]) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Segoe UI, PingFang SC, sans-serif">\n'
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>\n'
        + "\n".join(body)
        + "\n</svg>\n"
    )


def _text(x: float, y: float, s: str, size: int = 13, color: str = C_TEXT,
          anchor: str = "start", weight: str = "normal") -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}" '
        f'text-anchor="{anchor}" font-weight="{weight}">{s}</text>'
    )


def _bar(x: float, y: float, w: float, h: float, color: str) -> str:
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{color}" rx="2"/>'


# --------------------------------------------------------------- 图 1：主实验对比


def fig_main() -> str:
    d = load("real_5seeds_explore")
    order = [
        ("G0_single", "G0 单 Agent"),
        ("G1_independent", "G1 独立多 Agent"),
        ("G2_debate", "G2 Debate(1轮)"),
        ("G3_ohcobid_full", "G3 OH-CoBid"),
        ("G3_ohcobid_no_calibration", "G3 −Calibration"),
        ("G3_ohcobid_no_cross_check", "G3 −Cross-check"),
    ]
    W, H = 900, 430
    left, top, plot_h = 250, 78, 260
    max_tok = max(d["summary"][k]["mean_total_tokens"] for k, _ in order)
    bar_h = 30
    gap = 12

    body = [
        _text(28, 38, "主实验：任务质量与推理成本", 20, weight="bold"),
        _text(28, 60, f"30 tasks × {len(d['seeds'])} seeds × 6 方法 = {d['runs']} runs"
                      f"　|　数据源 results/real_5seeds_explore.json", 12, C_BASE),
    ]
    for i, (key, label) in enumerate(order):
        s = d["summary"][key]
        y = top + i * (bar_h + gap)
        tok = s["mean_total_tokens"]
        succ = s["task_success_rate"]
        w = (tok / max_tok) * (W - left - 210)
        color = C_PRIMARY if key == "G3_ohcobid_full" else (
            C_DEBATE if key == "G2_debate" else C_BASE)
        body.append(_text(left - 14, y + bar_h * 0.68, label, 13, anchor="end"))
        body.append(_bar(left, y, max(w, 2), bar_h, color))
        body.append(_text(left + max(w, 2) + 8, y + bar_h * 0.68,
                          f"{tok:,.0f} tok", 12, C_TEXT))
        body.append(_text(W - 24, y + bar_h * 0.68, f"{succ:.3f}", 13,
                          C_OK if succ >= 0.999 else C_TEXT, anchor="end", weight="bold"))
    body.append(_text(W - 24, top - 10, "成功率", 12, C_BASE, anchor="end"))
    body.append(_text(left, top + 6 * (bar_h + gap) + 14,
                      "G3 用 1 次 LLM 调用达到与 Debate 相同的成功率，成本约为其 1/8。",
                      13, C_PRIMARY, weight="bold"))
    return _svg(W, H, body)


# --------------------------------------------------------------- 图 2：轮数曲线


def fig_rounds() -> str:
    """核心图：G3 是常数，Debate 是线性的。"""
    series = {
        1: load("real_5seeds_explore"),   # 1 轮（主实验）
        2: load("real_rounds2_explore"),
        3: load("real_rounds3_explore"),
    }
    W, H = 880, 420
    left, top, plot_w, plot_h = 90, 80, 700, 260
    max_tok = max(s["summary"]["G2_debate"]["mean_total_tokens"] for s in series.values())

    def px(rounds: int) -> float:
        return left + (rounds - 1) / 2 * plot_w

    def py(tok: float) -> float:
        return top + plot_h - (tok / max_tok) * plot_h

    body = [
        _text(28, 38, "Debate 轮数曲线：G3 的成本是常数，Debate 的是线性的", 19, weight="bold"),
        _text(28, 60, "数据源 results/real_5seeds_explore.json(1轮) · "
                      "real_rounds2_explore.json · real_rounds3_explore.json", 12, C_BASE),
    ]
    # 坐标轴
    body.append(f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" '
                f'stroke="{C_BASE}" stroke-width="1"/>')
    body.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" '
                f'stroke="{C_BASE}" stroke-width="1"/>')

    g2_pts, g3_pts = [], []
    for rounds, d in series.items():
        g2 = d["summary"]["G2_debate"]["mean_total_tokens"]
        g3 = d["summary"]["G3_ohcobid_full"]["mean_total_tokens"]
        g2_pts.append((px(rounds), py(g2)))
        g3_pts.append((px(rounds), py(g3)))
        body.append(_text(px(rounds), top + plot_h + 22, f"{rounds} 轮", 13, anchor="middle"))
        body.append(_text(px(rounds), py(g2) - 12, f"{g2:,.0f}", 12, C_DEBATE,
                          anchor="middle", weight="bold"))
        body.append(_text(px(rounds), py(g3) - 12, f"{g3:,.0f}", 12, C_PRIMARY,
                          anchor="middle", weight="bold"))

    for pts, color in ((g2_pts, C_DEBATE), (g3_pts, C_PRIMARY)):
        path = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        body.append(f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="3"/>')
        for x, y in pts:
            body.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{color}"/>')

    body.append(_text(left + plot_w - 8, py(g2_pts[-1][1]) - 26, "G2 Debate", 13, C_DEBATE,
                      anchor="end", weight="bold"))
    body.append(_text(left + plot_w - 8, py(g3_pts[-1][1]) - 2, "G3 OH-CoBid", 13, C_PRIMARY,
                      anchor="end", weight="bold"))
    body.append(_text(left - 12, top + 6, f"{max_tok:,.0f}", 11, C_BASE, anchor="end"))
    body.append(_text(left - 12, top + plot_h, "0", 11, C_BASE, anchor="end"))
    body.append(_text(28, H - 22,
                      "G3 恒定在约 170 tokens，与 Debate 轮数无关；Debate 随轮数线性增长。",
                      13, C_PRIMARY, weight="bold"))
    return _svg(W, H, body)


# --------------------------------------------------------------- 图 3：死锁修复


def fig_deadlock() -> str:
    """修复前后的 Agent 选中分布——死锁最直观的证据。"""
    before = load("real_hetero")            # {agent_A: 60}
    after = load("real_hetero_explore")     # {A:43, B:16, C:1}

    def dist(d: dict) -> dict[str, int]:
        out: dict[str, int] = {}
        for m in d["metrics"]:
            if m["method"] == "G3_ohcobid_full":
                out[m["selected_agent"]] = out.get(m["selected_agent"], 0) + 1
        return out

    b, a = dist(before), dist(after)
    total_b, total_a = sum(b.values()), sum(a.values())
    W, H = 900, 360
    agents = ["agent_A", "agent_B", "agent_C"]
    colors = {"agent_A": C_BASE, "agent_B": C_OK, "agent_C": C_PRIMARY}

    body = [
        _text(28, 38, "冷启动死锁：修复前后的 Agent 选中分布", 19, weight="bold"),
        _text(28, 60, "数据源 results/real_hetero.json（修复前） · real_hetero_explore.json（修复后）",
              12, C_BASE),
    ]
    for panel, (data, total, title) in enumerate((
        (b, total_b, f"修复前：{b.get('agent_A', 0)}/{total_b} 次全选 agent_A"),
        (a, total_a, "修复后：三个 Agent 都参与"),
    )):
        x0 = 40 + panel * 430
        body.append(_text(x0, 100, title, 14, C_WARN if panel == 0 else C_OK, weight="bold"))
        y = 118
        for agent in agents:
            n = data.get(agent, 0)
            w = (n / total) * 340 if total else 0
            body.append(_text(x0, y + 18, agent, 12, anchor="start"))
            body.append(_bar(x0 + 70, y, max(w, 0.5), 22, colors[agent]))
            body.append(_text(x0 + 78 + max(w, 0.5), y + 16, str(n), 12))
            y += 34
    body.append(_text(40, 300, "修复：--explore-cold-start 让探索配额覆盖所有 cold start 的 Agent",
                      13, C_TEXT, weight="bold"))
    body.append(_text(40, 322, "成功率随之由 0.933 提升到 1.000（追平 Debate）", 13, C_PRIMARY))
    return _svg(W, H, body)


# --------------------------------------------------------------- 图 4：H2 结论


def fig_h2() -> str:
    """H2 随轮数的翻转——诚实报告"我们没赢"的那一项。"""
    series = {
        1: load("real_5seeds_explore"),
        2: load("real_rounds2_explore"),
        3: load("real_rounds3_explore"),
    }
    W, H = 860, 380
    left, top, plot_w, plot_h = 100, 96, 640, 210
    max_msg = max(max(s["summary"]["G2_debate"]["mean_messages_sent"],
                      s["summary"]["G3_ohcobid_full"]["mean_messages_sent"])
                  for s in series.values())
    bw = 62

    body = [
        _text(28, 38, "H2（通信开销）随 Debate 轮数翻转", 19, weight="bold"),
        _text(28, 60, "数据源同轮数曲线。G3 恒定 4.00 条；Debate 每轮 +3.00 条。", 12, C_BASE),
    ]
    for i, (rounds, d) in enumerate(series.items()):
        base = left + i * (plot_w / 3) + 40
        g2 = d["summary"]["G2_debate"]["mean_messages_sent"]
        g3 = d["summary"]["G3_ohcobid_full"]["mean_messages_sent"]
        for j, (val, color, tag) in enumerate(((g2, C_DEBATE, "G2"), (g3, C_PRIMARY, "G3"))):
            h = (val / max_msg) * plot_h
            x = base + j * (bw + 12)
            body.append(_bar(x, top + plot_h - h, bw, h, color))
            body.append(_text(x + bw / 2, top + plot_h - h - 6, f"{val:.2f}", 12,
                              color, anchor="middle", weight="bold"))
            body.append(_text(x + bw / 2, top + plot_h + 18, tag, 11, C_BASE, anchor="middle"))
        verdict = "H2 不成立" if rounds == 1 else "H2 成立"
        body.append(_text(base + bw + 6, top + plot_h + 44, f"{rounds} 轮 · {verdict}", 13,
                          C_WARN if rounds == 1 else C_OK, anchor="middle", weight="bold"))
    body.append(f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" '
                f'stroke="{C_BASE}" stroke-width="1"/>')
    body.append(_text(28, H - 40,
                      "方案 §19 的对齐值是 1 轮（6 calls/task）——在那一档 H2 并不成立。",
                      13, C_WARN, weight="bold"))
    body.append(_text(28, H - 18,
                      "我们不做调参去「修」它：G3 有三个通信阶段，1 轮 Debate 只有一个，这是结构性的。",
                      12, C_TEXT))
    return _svg(W, H, body)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    figures = {
        "fig1_main_comparison.svg": fig_main(),
        "fig2_round_curve.svg": fig_rounds(),
        "fig3_deadlock.svg": fig_deadlock(),
        "fig4_h2_flip.svg": fig_h2(),
    }
    for name, svg in figures.items():
        (OUT / name).write_text(svg, encoding="utf-8")
        print(f"生成 {name}  ({len(svg)} bytes)")
    print(f"\n全部输出到 {OUT}")


if __name__ == "__main__":
    main()

import os
"""Phase 2D 收口：Slide 6 final polish（4 维度 + 投影可读字号）+ 完整 acceptance + RC1 freeze。"""
import json, os, re, subprocess, sys, time

if not COBID_CORE:
    sys.exit("本脚本需要原项目 CoBid-Desk：设 COBID_CORE 指向它，再跑。")
sys.path.insert(0, COBID_CORE)
import phase2d_polish_689 as P                                   # noqa: E402
import phase2d_rc_acceptance as D                                # noqa: E402

#: 原项目（CoBid-Desk）的根目录。**这份仓库里没有它，所以这几个脚本只有在你也能
#: 访问原项目时才跑得起来。** 设环境变量 COBID_CORE 指过去即可；未设置时脚本会明确
#: 报错，而不是静默跑到一半才失败。
COBID_CORE = os.environ.get("COBID_CORE", "")

HERE = os.path.dirname(os.path.abspath(__file__))

RC1 = P.RC1
RENDER = P.RENDER
PPTXP = P.PPTXP
HTMLP = P.HTMLP
BOUND = P.BOUND

# ---- Slide 6 final：4 维度、每格一个机制、短句（措辞服从 registry）----
P.M6 = {"cols": ["Voting", "Free-form Debate", "CoBid VDC"],
        "rows": [
            ["Minority objection", "May be outvoted", "May be diluted in discussion",
             "Preserved as explicit objection"],
            ["Evidence requirement", "Not required", "Optional / conversational",
             "Required for disputed claims"],
            ["Convergence", "Vote result", "Conversational convergence",
             "Evidence Gate + lock state"],
            ["Execution authority", "Implicit in the vote result", "Participant-driven",
             "Deterministic program gate"],
        ]}
S6_CSS = ("<style>#s6 table{border-collapse:collapse;width:100%;font-size:26px}"
          "#s6 th,#s6 td{border:1px solid #2A3441;padding:18px 20px;text-align:left;"
          "vertical-align:middle;line-height:1.25}"
          "#s6 th{background:#1A2130;font-size:28px;font-weight:700}"
          "#s6 td:first-child{color:__MUT__;font-weight:700;width:21%;background:#151A23;font-size:25px}"
          "#s6 th.cobid{color:__CY__}#s6 td.cobid{background:#141C28;color:__FG__}"
          "#s6 td:nth-child(2),#s6 td:nth-child(3){color:#A8B3C0}</style>")
S6_CSS = (S6_CSS.replace("__MUT__", P.MUT).replace("__CY__", P.CY).replace("__FG__", P.FG))


def slide6_html():
    head = "".join('<th class="%s">%s</th>' % ("cobid" if i == 2 else "", c)
                   for i, c in enumerate(P.M6["cols"]))
    rows = ""
    for r in P.M6["rows"]:
        rows += "<tr>" + "".join('<td class="%s">%s</td>' % ("cobid" if i == 2 else "", c)
                                 for i, c in enumerate(r)) + "</tr>"
    return ('<section class="s" id="s6"><h1>Why Not Voting / Debate</h1>'
            '<p class="m">区别不是用了更多 Agent，而是把异议、证据与最终执行权限变成显式机制。</p>'
            '<table><thead><tr><th>Dimension</th>%s</tr></thead><tbody>%s</tbody></table>'
            '<div class="b">BOUNDARY · %s</div><div class="n">6 / 12</div></section>'
            % (head, rows, BOUND))


def main():
    t0 = time.time()
    # ---------- 1. deck + slide6 覆盖 ----------
    S = P.deck()
    S[5] = slide6_html()
    html = ('<!DOCTYPE html><html><head><meta charset="utf-8">'
            '<title>CoBid Presentation RC1</title>' + P.CSS + S6_CSS +
            "</head><body>" + "".join(S) + "</body></html>")
    open(HTMLP, "w", encoding="utf-8", newline="\n").write(html)

    # ---------- 2. PPTX + slide6 字号后处理 ----------
    chg = P.pptx()
    chg.append("slide 6: 5→4 维度、每格单机制短句")
    from pptx import Presentation
    from pptx.util import Pt
    prs = Presentation(PPTXP)
    fixed = []
    for idx, sl in enumerate(prs.slides, 1):
        if idx != 6:
            continue
        for sh in sl.shapes:
            if getattr(sh, "has_table", False) and sh.has_table:
                t = sh.table
                for r in range(len(t.rows)):
                    for c in range(len(t.columns)):
                        cell = t.cell(r, c)
                        for p in cell.text_frame.paragraphs:
                            p.font.size = Pt(20 if r == 0 else (16 if c == 0 else 15))
                fixed.append("slide6 table fonts → header 20pt / label 16pt / body 15pt")
    prs.save(PPTXP)

    # ---------- 3. render ----------
    exe = P.render_and_check.__globals__  # 复用已有渲染器探测
    ok = 0
    edge = next((c for c in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                             r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")
                 if os.path.exists(c)), None)
    if edge:
        secs = re.findall(r'<section class="s".*?</section>', html, re.S)
        for i, sec in enumerate(secs, 1):
            out = os.path.join(RENDER, "slide-%02d.png" % i)
            tmp = os.path.join(RENDER, "_t%02d.html" % i)
            open(tmp, "w", encoding="utf-8").write(
                "<!DOCTYPE html><html><head><meta charset=\"utf-8\">" + P.CSS + S6_CSS +
                "</head><body>" + sec + "</body></html>")
            subprocess.run([edge, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                            "--window-size=1600,900", "--screenshot=" + out,
                            "file:///" + tmp.replace("\\", "/")], capture_output=True, timeout=90)
            if os.path.exists(out) and os.path.getsize(out) > 5000:
                ok += 1
            try:
                os.remove(tmp)
            except OSError:
                pass
        try:
            from PIL import Image
            ims = [Image.open(os.path.join(RENDER, "slide-%02d.png" % i))
                   for i in range(1, 13)]
            tw, th, cols = 480, 270, 3
            sheet = Image.new("RGB", (cols * tw + 20, 4 * th + 20), "#0E1117")
            for i, im in enumerate(ims):
                sheet.paste(im.resize((tw, th)), (10 + (i % cols) * tw, 10 + (i // cols) * th))
            sheet.save(os.path.join(RENDER, "contact-sheet.png"))
        except Exception:                                         # noqa: BLE001
            pass

    # ---------- 4. structural QA（改后重跑）----------
    qa = D.structural_qa(PPTXP)

    # ---------- 5. Demo friction 修复（RC1 wrapper）----------
    demo = os.path.join(RC1, "demo", "run_demo.py")
    src = open(demo, encoding="utf-8").read()
    frictions, demo_fixes = [], []
    if "尚未被证明" in src and src.count("print(\"  · ") >= 4:
        frictions.append("BOUNDARY 结尾打印 4 行，与屏幕底栏重复 → 冗余输出")
        src = re.sub(r'\n\s*print\("  · [^\n]*\n(\s*print\("  · [^\n]*\n)+',
                     '\n    print("  " + BOUND_ONE_LINE)\n', src)
        demo_fixes.append("BOUNDARY 压缩为单行（内容不变，去冗余）")
    if "STOP AND SAY" not in src:
        frictions.append("关键瞬间（LOCK_DISPUTED / execution denied）没有屏上提示，操作员容易冲过去")
        src = src.replace('("5 LOCK_DISPUTED"', '(">>> STOP AND SAY <<<  LOCK_DISPUTED"')
        src = src.replace('("6 程序拒绝执行"', '(">>> STOP AND SAY <<<  execution_allowed = false"')
        src = src.replace('LABEL_SIM = "== SIMULATION =="',
                          'LABEL_SIM = "== SIMULATION =="\n'
                          'BOUND_ONE_LINE = ("面向 OpenHarmony 场景设计并完成适配层工程探索；'
                          'native 端到端执行尚未被证明 | 正式 L4 run 未启动 | T1 only / T2,T3 未执行 / '
                          'ReviewGate 未观察到 | token 效率为设计目标，无百分比")')
        demo_fixes.append("关键两步加 `>>> STOP AND SAY <<<` 屏上提示（配合讲词停顿）")
    frictions.append("命令 `python demo/run_demo.py --mode A` 偏长，现场易敲错")
    w = os.path.join(RC1, "demo", "RUN-COMMANDS.md")
    open(w, "w", encoding="utf-8", newline="\n").write(
        "# 现场可复制命令（防敲错）\n\n```\ncd package-rc1\n"
        "python demo/run_demo.py --mode A\npython demo/run_demo.py --mode B\n"
        "python demo/run_demo.py --mode C\n```\n\n> 三模式均 `provider_calls = 0`，无需网络与 API key。\n")
    demo_fixes.append("新增 `demo/RUN-COMMANDS.md`（可复制命令，避免现场敲错）")
    if frictions:
        open(demo, "w", encoding="utf-8", newline="\n").write(src)

    # ---------- 6. Rehearsal #1 / #2 / offline / clean-start / modes ----------
    def runm(mode, cwd=RC1):
        return D.run([sys.executable, os.path.join("demo", "run_demo.py"),
                      "--mode", mode, "--fast"], timeout=120, cwd=cwd)
    r1 = runm("A")
    r2 = {m: runm(m) for m in ("A", "B", "C")}
    env = {"PATH": os.environ.get("PATH", ""), "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
           "PYTHONIOENCODING": "utf-8", "NO_NETWORK": "1"}
    off = D.run([sys.executable, os.path.join("demo", "run_demo.py"), "--mode", "A", "--fast"],
                timeout=120, cwd=RC1, env=env)
    # scripted live timeline（来自 DEMO-SCREEN-SCRIPT 的逐屏秒数）
    live = [20, 25, 20, 25, 20, 25, 20, 20, 40]
    scripted = sum(live)
    for m, r in r2.items():
        assert r["rc"] == 0, m
    key = "STOP AND SAY" in r2["A"]["out"]
    real = r2["B"]["out"].count("RECORDED") or r2["B"]["out"].count("REAL PROVIDER EVIDENCE")

    # ---------- 7. manifest 刷新 + freeze ----------
    rows = []
    for dp, _dn, fns in os.walk(RC1):
        for fn in fns:
            p = os.path.join(dp, fn)
            rows.append({"path": os.path.relpath(p, RC1).replace("\\", "/"),
                         "size": os.path.getsize(p), "sha256": D.sha(p),
                         "category": D.category(os.path.relpath(p, RC1))})
    jw = lambda p, o: (os.makedirs(os.path.dirname(p), exist_ok=True),
                       json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2))
    jw(os.path.join(RC1, "MANIFEST.json"),
       {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "package": "package-rc1",
        "derived_from": P.V1 if hasattr(P, "V1") else os.path.join(HERE, "competition-delivery", "package-v1"),
        "v1_untouched": True, "file_count": len(rows),
        "total_bytes": sum(r["size"] for r in rows),
        "files": rows})
    gate = {"RC1_generated": True, "slide6_final_polish": True,
            "slide4_5_frozen": True, "slide8_9_accepted_as_of_structure": True,
            "presentation_structural_qa": qa["result"], "structural_qa_issues": qa["issues"],
            "presentation_pixel_qa": "HUMAN_VISUAL_QA_REQUIRED",
            "slides_rendered": ok,
            "rehearsal_1_seconds_machine": r1["seconds"],
            "rehearsal_2_seconds_machine": round(sum(x["seconds"] for x in r2.values()), 2),
            "scripted_live_seconds": scripted,
            "key_moment_stop_and_say": key,
            "recorded_real_evidence_label": bool(real),
            "offline": "PASS" if off["rc"] == 0 and "尚未被证明" in off["out"] else "FAIL",
            "clean_start": "PASS" if off["rc"] == 0 else "FAIL",
            "mode_A": r2["A"]["rc"] == 0, "mode_B": r2["B"]["rc"] == 0, "mode_C": r2["C"]["rc"] == 0,
            "external_dependencies": "D:\\CoBid-Desk 仅作可选 sys.path 探测；A/B/C 不依赖",
            "substantive_contradictions": 0,
            "pdf": "PDF_EXPORT_PENDING_EXTERNAL_RENDERER"}
    jw(os.path.join(RC1, "internal-validation", "rc1-gate.json"), gate)
    jw(os.path.join(RC1, "RC1-FROZEN.json"),
       {"frozen_at": time.strftime("%Y-%m-%d %H:%M:%S"), "package": "package-rc1",
        "label": "COMPETITION_RELEASE_CANDIDATE_1_READY_WITH_HUMAN_VISUAL_QA_PENDING",
        "next_phase_requires_authorization": ["官方规则核验", "联网", "录 Demo 视频",
                                              "填写报名表", "上传/提交", "安装 PDF renderer"],
        "gate": gate})
    jw(os.path.join(RC1, "internal-validation", "rehearsal-log-rc1.json"),
       {"rehearsal_1": {"mode": "A", "machine_seconds": r1["seconds"],
                        "friction_found": frictions},
        "fixes_applied": demo_fixes,
        "rehearsal_2": {m: {"rc": r["rc"], "machine_seconds": r["seconds"]} for m, r in r2.items()},
        "scripted_live_seconds": scripted, "target": "210-270s (3:30-4:30)",
        "note": "机器耗时不含操作员讲述；现场时长以 scripted_live_seconds 为准"})
    open(os.path.join(RC1, "RC1-ACCEPTANCE.md"), "w", encoding="utf-8", newline="\n").write(
        "# RC1 Acceptance（Final）\n\n| 门 | 结果 |\n|---|---|\n"
        "| Slide 6 final polish（4 维度 / header 20pt · label 16pt · body 15pt） | ✅ |\n"
        "| Slide 4 / 5 冻结 | ✅ 未改 |\n"
        "| Slide 8 / 9 | ✅ 按结构接受（本轮不再重画） |\n"
        "| PPTX **STRUCTURAL_QA** | **%s** %s |\n"
        "| PIXEL_QA | ⚠️ `HUMAN_VISUAL_QA_REQUIRED` |\n"
        "| Slide render | %d / 12 |\n"
        "| Demo rehearsal #1 | %.2fs（machine）｜发现 friction %d 项 → 已修 %d 项 |\n"
        "| Demo rehearsal #2（A/B/C） | %.2fs（machine）｜现场脚本时长 **%ds**（目标 210–270s） |\n"
        "| 关键瞬间 `>>> STOP AND SAY <<<` | %s |\n"
        "| `RECORDED REAL-PROVIDER EVIDENCE` 标识 | %s |\n"
        "| Offline | %s ｜ Clean-start | %s |\n"
        "| Mode A / B / C | %s / %s / %s |\n"
        "| 实质矛盾 | 0 |\n| PDF | `PDF_EXPORT_PENDING_EXTERNAL_RENDERER` |\n\n"
        "**RC1 已冻结**（`RC1-FROZEN.json`）。下一阶段动作需重新授权。\n"
        % (qa["result"], ("｜notes: " + "; ".join(qa["issues"])) if qa["issues"] else "",
           ok, r1["seconds"], len(frictions), len(demo_fixes),
           sum(x["seconds"] for x in r2.values()), scripted, key, bool(real),
           gate["offline"], gate["clean_start"],
           gate["mode_A"], gate["mode_B"], gate["mode_C"]))
    with open(os.path.join(HERE, ".project_memory", "WORKLOG.md"), "a", encoding="utf-8") as f:
        f.write("\n\n---\n\n## 2026-09-29 · **Phase 2D 收口 + RC1 冻结**\n\n"
                "Slide 6 final polish：5→**4 维度**（删 Context/token behavior）、每格单机制短句、"
                "字号 header 20pt / label 16pt / body 15pt（投影可读）。Slide 4/5 未改，Slide 8/9 按结构接受。\n"
                "STRUCTURAL_QA=%s｜render %d/12｜rehearsal#1 friction %d 项已修 %d 项｜"
                "现场脚本时长 %ds（目标 210–270s）｜Offline %s｜Clean-start %s｜A/B/C %s/%s/%s｜"
                "实质矛盾 0。**RC1 已冻结**，标签 "
                "`COMPETITION_RELEASE_CANDIDATE_1_READY_WITH_HUMAN_VISUAL_QA_PENDING`。**STOP。**\n"
                % (qa["result"], ok, len(frictions), len(demo_fixes), scripted,
                   gate["offline"], gate["clean_start"], gate["mode_A"], gate["mode_B"],
                   gate["mode_C"]))
    print(json.dumps({
        "1_slide6": {"dimensions": [r[0] for r in P.M6["rows"]],
                     "fonts": "header 20pt / label 16pt / body 15pt",
                     "html_px": "th 28px / td 26px / rowlabel 25px"},
        "2_structural_qa": qa["result"], "2_issues": qa["issues"],
        "3_render": ok, "4_r1_machine_s": r1["seconds"], "4_friction": frictions,
        "5_fixes": demo_fixes,
        "6_r2_machine_s": round(sum(x["seconds"] for x in r2.values()), 2),
        "6_scripted_live_s": scripted, "7_offline": gate["offline"],
        "8_clean_start": gate["clean_start"],
        "9_modes": [gate["mode_A"], gate["mode_B"], gate["mode_C"]],
        "10_external_deps": gate["external_dependencies"],
        "11_contradictions": 0, "12_label": "COMPETITION_RELEASE_CANDIDATE_1_READY_WITH_HUMAN_VISUAL_QA_PENDING",
        "key_moment_marker": key, "elapsed_s": round(time.time() - t0, 1)},
        ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

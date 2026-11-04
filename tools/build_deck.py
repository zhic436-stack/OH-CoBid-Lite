#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 `docs/review/PPT-TEMPLATE-CONTENT.md` 生成一份内容完整的展示 PPT。

## 这个脚本干什么

生成 `deliverables/OH-CoBid-展示PPT.pptx`（14 页），内容来自
`docs/review/PPT-TEMPLATE-CONTENT.md`（2026-10-27 更新）。

## 为什么需要它

2026-10-27 检查发现仓库里 **5 份 PPT 没有一份含当前证据**：

    rc2/media/...deck.pptx          13 页   关键词命中 0
    docs/assets/OH-CoBid-deck.pptx  14 页   命中 0
    docs/assets/...文字版.pptx       17 页   命中 1（"170"）
    docs/assets/...图片版.pptx       17 页   命中 0（纯图）
    rc2/presentation/...V1.pptx     10-06

**全部是重定位之前的稿子。** 第 1 页标题还是
「让 AI 的每一次反对，都必须带上证据」，第 2 页数字还是 13.33% / 108.6。

## 它不做什么

- **不套官方模板的视觉样式** —— 官方模板在腾讯文档里，版式要人工套。
  这里生成的是**内容完整、结构正确**的稿子，视觉上朴素；
- **不保证和官方模板的页数一致** —— 官方模板有固定节，需要按它重排；
- **不加配图** —— 图在 `docs/assets/` 与 `docs/evidence/`，要不要放、放哪张是设计决定。

**⇒ 定位：一份「内容可以直接抄」的稿子，不是「可以直接交」的稿子。**

## 用法

    python tools/build_deck.py
    python tools/build_deck.py --out deliverables/xxx.pptx
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deliverables" / "OH-CoBid-展示PPT.pptx"

from pptx import Presentation  # noqa: E402
from pptx.dml.color import RGBColor  # noqa: E402
from pptx.util import Inches, Pt  # noqa: E402

#: 配色（朴素，不抢内容）
INK = RGBColor(0x1A, 0x1A, 0x1A)
MUTED = RGBColor(0x66, 0x66, 0x66)
ACCENT = RGBColor(0xC0, 0x39, 0x2B)
BG_SOFT = RGBColor(0xF5, 0xF5, 0xF7)


def _blank(prs: Presentation):
    return prs.slides.add_slide(prs.slide_layouts[6])   # 6 = 空白


def _text(slide, left, top, width, height, runs, *, size=18, color=INK,
          bold=False, spacing=1.0):
    """加一个文本框。

    `runs` 形状：`"一段文字"` 或 `[("第一段", {opts}), ("第二段", {}), ...]`
    —— **每个元组是一段**，不是一个盒子里的多段列表套列表。
    """
    items = runs if isinstance(runs, list) else [(runs, {})]
    # 容忍多套一层（[[(...)], [(...)]]）—— 那是第一版写错的地方
    flat = []
    for it in items:
        if isinstance(it, list):
            flat.extend(it)
        else:
            flat.append(it)
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    first = True
    for item in flat:
        text, opts = item if isinstance(item, tuple) else (item, {})
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.line_spacing = spacing
        # 同样要解析 `**粗体**` —— 否则正文里把星号印在纸上。
        # （`_table` 那边 2026-10-28 修过一次，这里是同一类漏法。）
        for seg_text, seg_bold in _split_bold(text):
            run = p.add_run()
            run.text = seg_text
            run.font.size = Pt(opts.get("size", size))
            run.font.bold = opts.get("bold", bold) or seg_bold
            run.font.color.rgb = opts.get("color", color)
    return box


def _title(slide, text, sub=None):
    _text(slide, Inches(0.8), Inches(0.5), Inches(11.7), Inches(0.9),
          text, size=32, bold=True)
    if sub:
        _text(slide, Inches(0.8), Inches(1.25), Inches(11.7), Inches(0.6),
              sub, size=15, color=MUTED)


def _kicker(slide, text):
    _text(slide, Inches(0.8), Inches(6.7), Inches(11.7), Inches(0.4),
          text, size=11, color=MUTED)


def _split_bold(text: str) -> list[tuple[str, bool]]:
    """把 `a**b**c` 拆成 `[("a", False), ("b", True), ("c", False)]`。

    成对的 `**` 才算粗体；落单的 `**` 原样保留（宁可显示星号，也不要吞字）。
    """
    chunks = text.split("**")
    # `**` 出现奇数次 = 有落单的。**这时整段原样返回**，不要吞。
    #
    # 2026-10-28 踩到：第一版对落单的 `**` 是「丢掉标记、保留文字」，
    # 于是「**不用等模型」会渲染成「不用等模型」—— **静默改了内容**。
    # 静默改文本比印个星号更糟：印出来至少看得见，改了没人知道。
    #
    # 现在落单就原样留着，让 `check_deck_layout` 的字面量检查把它拦下来。
    if len(chunks) % 2 == 0:
        return [(text, False)]
    parts: list[tuple[str, bool]] = []
    for i, chunk in enumerate(chunks):
        if chunk == "":
            continue
        # 偶数下标是普通文本，奇数下标是粗体
        parts.append((chunk, i % 2 == 1))
    if not parts:
        return [("", False)]
    return parts


def _table(slide, left, top, width, rows, *, col_widths=None, size=14,
           header_fill=BG_SOFT):
    n_rows, n_cols = len(rows), len(rows[0])
    height = Inches(0.42) * n_rows
    shape = slide.shapes.add_table(n_rows, n_cols, left, top, width, height)
    tbl = shape.table
    if col_widths:
        total = sum(col_widths)
        for i, w in enumerate(col_widths):
            tbl.columns[i].width = int(width * w / total)
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            cell = tbl.cell(r, c)
            # **`**粗体**` 要真的变粗，不能把星号印在纸上。**
            #
            # 2026-10-28 发现：原来 `cell.text = str(val)` 直接把 markdown 原文写进去，
            # 于是整份 PPT 的表格里**残留 34 处 `**` 字面量** —— 评审看到的是
            # 「**没有替代**」而不是加粗的「没有替代」。
            #
            # 这个缺陷从第一版就在，谁也没看出来（因为它不影响任何闸门，
            # `check_deck_layout` 只算字数与坐标）。是逐字读渲染文本才发现的。
            segments = _split_bold(str(val))
            cell.text = ""
            para = cell.text_frame.paragraphs[0]
            for text, is_bold in segments:
                run = para.add_run()
                run.text = text
                run.font.size = Pt(size)
                run.font.bold = (r == 0) or is_bold
                run.font.color.rgb = INK
            if r == 0:
                cell.fill.solid()
                cell.fill.fore_color.rgb = header_fill
    return tbl


# ---------------------------------------------------------------- 14 页

def build() -> Presentation:
    prs = Presentation()
    prs.slide_width = Inches(13.33)
    prs.slide_height = Inches(7.5)

    # 1 封面
    s = _blank(prs)
    _text(s, Inches(0.9), Inches(2.2), Inches(11.5), Inches(1.4),
          "OH-CoBid", size=56, bold=True)
    _text(s, Inches(0.9), Inches(3.6), Inches(11.5), Inches(1.2),
          [[("多台鸿蒙设备一起决定一件事时，最难的不是连得上，", {})],
           [("是「谁有权决定可以执行」。", {"bold": True, "color": ACCENT})]],
          size=22)
    _text(s, Inches(0.9), Inches(5.3), Inches(11.5), Inches(0.6),
          "2026 开源鸿蒙大学生创新大赛 · 系统与技术创新赛道", size=15, color=MUTED)
    _kicker(s, "把这件事做成可执行的协议，并在鸿蒙应用进程里用 C 实现它的核心")

    # 2 问题
    s = _blank(prs)
    _title(s, "问题：分歧无法判定", "多 Agent 一起做决定，最实际的那一关在这里")
    _text(s, Inches(0.8), Inches(2.1), Inches(11.7), Inches(4.2),
          [[("一群 AI 达成一致，不代表结论正确。", {"bold": True, "size": 22})],
           [("", {"size": 10})],
           [("通行的做法是让它们多轮讨论直到达成一致。两个问题在边缘设备上会被放大：", {"size": 17})],
           [("① 调用次数与等待时间；② 吵完之后没人能判定谁对。", {"size": 17})],
           [("", {"size": 10})],
           [("我们换一个思路：不要求共识，只要求每一条有效反对都被解决。",
             {"size": 20, "bold": True, "color": ACCENT})]])
    _kicker(s, "来源：docs/作品简介.md §一")

    # 3 机制
    s = _blank(prs)
    _title(s, "机制：反对必须带证据，未解决就锁不上")
    _text(s, Inches(0.8), Inches(1.8), Inches(11.7), Inches(4.6),
          [[("· 反对必须指得回任务证据 —— 没有证据的反对不生效", {"size": 19})],
           [("· 有未解决的阻塞性异议 → 结论降级为「有争议」，锁不上、执行不了",
             {"size": 19})],
           [("· 异议走单向状态机：提出 → 核验 → 成立/驳回 → 解决/归档", {"size": 19})],
           [("· 归档后不能复活；要重开必须以新异议提出，并受代次上限约束",
             {"size": 19})],
           [("· **异议授权**：只有发起方/参与方能对本任务提异议；合成来源只能由传输层声明 ——"
             "**谁能提、凭什么叫数，是规则不是自觉**", {"size": 19, "color": ACCENT})],
           [("· **等太久按「不可达」处理，不按「没意见」处理**（硬截止）",
             {"size": 19, "color": ACCENT})],
           [("", {"size": 10})],
           [("前一条防「靠不断补证据无限续命」；后一条防「一次网络卡顿伪造出一致同意」——",
             {"size": 16, "color": MUTED})],
           [("「什么都没发生」看起来和「一切顺利」一模一样。",
             {"size": 16, "color": MUTED})]])
    _kicker(s, "来源：src/ohcobid/protocol/vdr.py · docs/evidence/VDR-GATE-AUDIT.md")

    # 4 两个数字
    s = _blank(prs)
    _title(s, "结果：一次调用，错的不上路", "同一份 900 次主实验数据，每个数可从 results/ 重算")
    _table(s, Inches(0.8), Inches(2.0), Inches(11.7), [
        ["", "我们", "一轮 Debate"],
        ["模型调用", "1 次", "6 次"],
        ["平均 tokens", "170.0", "1,413.4"],
        ["错误答案进入执行（难题集）", "0 / 20", "约 10 / 20"],
    ], col_widths=[3, 1, 1])
    _kicker(s, "来源：docs/evidence/NUMBER-PROVENANCE.md · python tools/verify_headline_numbers.py")

    # 4.5 四件可核对的贡献（**论证先行**：先讲贡献，再讲载体）
    s = _blank(prs)
    _title(s, "鸿蒙赛道上，贡献在哪四件事上",
           "不是「用了多少 kit、写了多少行 C」—— 那度量的是适配广度与下沉深度，不是创新程度")
    _text(s, Inches(0.85), Inches(1.95), Inches(11.6), Inches(4.4), [
        [("① 可复用协议  ", {"size": 19, "bold": True, "color": ACCENT}),
         ("@ohcobid/framework 被一个**包名故意不同**的独立工程用一行 file: 依赖接进去",
          {"size": 17})],
        [("    证据：ohos-app-reuse-fixture（不是「我们自己的 App 也在用」）", {"size": 14, "color": MUTED})],
        [("", {"size": 8})],
        [("② 设备生命周期适配  ", {"size": 19, "bold": True, "color": ACCENT}),
         ("发现服务必须挂在 onWindowStageCreate 之后，否则冷启动时系统直接拒", {"size": 17})],
        [("    证据：697 ms 冷启动 · force-stop 后 3 次重试降级 · 同一 pid 重连成功", {"size": 14, "color": MUTED})],
        [("", {"size": 8})],
        [("③ 故障语义  ", {"size": 19, "bold": True, "color": ACCENT}),
         ("F1–F5 五类，且**改变控制流**：F5 由传输层显式注入、无条件阻断", {"size": 17})],
        [("    证据：联系不上时不知道自己错过了什么异议 —— 不注入就会被当成「没异议」", {"size": 14, "color": MUTED})],
        [("", {"size": 8})],
        [("④ 执行权限门控  ", {"size": 19, "bold": True, "color": ACCENT}),
         ("有未解决的有效异议 → lock_disputed，锁不上、执行不了", {"size": 17})],
        [("    证据：单向状态机 + 按历史判定的门 + 可审计记录。**是执行资格门控，不是沙箱隔离**",
          {"size": 14, "color": MUTED})],
    ])
    _kicker(s, "逐条展开：作品简介 §一 · 证据索引见 docs/README.md")

    # 5 鸿蒙栈图 —— **载体说明，不是创新层级的论证**
    s = _blank(prs)
    _title(s, "鸿蒙侧：先说清边界，再说贡献")
    _text(s, Inches(1.0), Inches(1.75), Inches(11.2), Inches(1.0),
          [[("我们没有修改 OpenHarmony 框架层 —— 没动内核 / 驱动 / 系统服务，也没提交补丁。",
             {"size": 17})],
           [("所以下面这张图只说明「跑在哪里」：调框架 API 不等于扩展框架，写 C 也不自动等于系统级创新。",
             {"size": 15, "color": MUTED})]])
    _text(s, Inches(1.0), Inches(3.05), Inches(11.0), Inches(2.9),
          [[("别的应用    ArkTS 业务代码", {"size": 18})],
           [("框架层      @ohcobid/framework      ← 协议打包成共享包（9 子系统 / 18 API）",
             {"size": 18, "bold": True})],
           [("原生层      libohcobid_native.so    ← 自己写的 C（NAPI 之下，2,941 行）",
             {"size": 18, "bold": True, "color": ACCENT})],
           [("系统层      内核 / 驱动 / 系统服务   ← 没有做（边界见第 12 页）",
             {"size": 18, "color": MUTED})]])
    _kicker(s, "18 个 API = 适配广度 · 2,941 行 C = 下沉深度 · "
               "**两者都不是创新程度的标尺**；贡献是四条可核对的：协议 / 生命周期 / 故障语义 / 执行门控")

    # 6 原生层三件事
    s = _blank(prs)
    _title(s, "原生层做了什么：三件事，都在设备上量过")
    _table(s, Inches(0.8), Inches(1.9), Inches(11.7), [
        ["做了什么", "设备实测"],
        ["分帧编解码下沉到 C", "C 199 ns vs ArkTS 6,030 ns = 30.3x，输出逐字节相同"],
        ["自己写 TCP 服务端", "socket/bind/listen + poll 循环；8 连接 × 200 帧 = 22,599 帧/秒"],
        ["异议状态机下沉到 C", "RESOLVED → OPEN 被拒（不可复活）"],
    ], col_widths=[1, 2], size=15)
    _kicker(s, "来源：docs/evidence/DEVICE-PERFORMANCE.md · 设备日志 docs/evidence/screens/")

    # 7 形式化
    s = _blank(prs)
    _title(s, "第三层：机制本身可被检验", "命题点名要求「形式化建模」——我们做了异议状态机那一块")
    _text(s, Inches(0.8), Inches(1.9), Inches(11.7), Inches(4.6),
          [[("TLA+ 写了状态机，TLC 穷尽 1,713 个可达状态，四条性质成立：",
             {"size": 18})],
           [("", {"size": 8})],
           [("  Safety            有在途的阻塞异议就锁不上", {"size": 17})],
           [("  MutualExclusion   执行许可只置位一次", {"size": 17})],
           [("  NoResurrection    归档不可复活", {"size": 17})],
           [("  Termination       预算耗尽后一定收敛", {"size": 17})],
           [("", {"size": 8})],
           [("TLC 中途抓到了我建模时的两个真错误（预算轮允许复活、缺公平性）。",
             {"size": 17, "bold": True})],
           [("如果模型第一版就通过，那它大概什么也没验。", {"size": 17, "color": ACCENT})]])
    _kicker(s, "Model checking completed. No error has been found. · docs/evidence/formal/tlc-output.txt")

    # 8 对抗测试
    s = _blank(prs)
    _title(s, "对抗测试：两个独立校验器，32 条受控缺陷")
    _table(s, Inches(0.8), Inches(1.9), Inches(11.7), [
        ["校验器", "读标准答案吗", "检出率", "漏检率", "误报率"],
        ["自证（被测检查器）", "不读", "100%", "0%", "0%"],
        ["评分器（独立评判器）", "读", "100%", "0%", "0%"],
    ], col_widths=[2, 1, 1, 1, 1], size=15)
    _text(s, Inches(0.8), Inches(4.3), Inches(11.7), Inches(2.2),
          [[("「误报率」这一列是关键：一个「全部拒绝」的校验器检出率也是 100%，但它没有用。",
             {"size": 17})],
           [("", {"size": 8})],
           [("它一上线就抓到一个真漏检：json_object_match 只比对期望里有的键，"
             "答案多出来的字段一律不管。修法是并存，不是篡改历史。",
             {"size": 16, "color": MUTED})]])
    _kicker(s, "python tools/adversarial_suite.py --verbose · docs/safety/ADVERSARIAL-VALIDATION.md")

    # 8.5 三件能在命令行当场核的事
    s = _blank(prs)
    _title(s, "三件能当场核对的事（各自一条命令）",
           "不是「我们做了」，是「你可以自己跑一遍，包括看它被改坏时会不会红」")
    _table(s, Inches(0.7), Inches(1.85), Inches(11.9), [
        ["主张", "怎么核", "结果"],
        ["**证据证书**：结论 + 规则版本 + 答案摘要封成一条，**能重算**",
         "python tools/verify_evidence.py --tamper",
         "诚实 2/2 通过；篡改结论 → 被拒"],
        ["门控**不读标准答案**也能抓错", "python tools/no_expected_baseline.py",
         "错答进入执行 16 → 4（到不了 0，因为判不了「非最优」）"],
        ["两实现**判定一致**", "python tools/check_conformance.py",
         "17 条已映射用例全部一致"],
    ], col_widths=[3, 4, 3], size=13)
    _text(s, Inches(0.7), Inches(4.05), Inches(11.9), Inches(2.5),
          [[("第二行那个「到不了 0」是刻意的诚实：", {"size": 17, "bold": True}),
            ("主实验的 0/20 是**结构性保证**（checker 与评分器共用一套规则），", {"size": 16})],
           [("不是检出能力。把这两件事分开量，比把前者说成后者更值钱。", {"size": 16})],
           [("", {"size": 8})],
           [("第三行抓到过一处真分叉：ArkTS 的 numeric_exact 认不出「答案是 42」，"
             "已对齐，并留了变异测试守着。", {"size": 15, "color": MUTED})]])
    _kicker(s, "docs/safety/NO-EXPECTED-VALIDATION.md · docs/safety/CROSS-IMPLEMENTATION-CONFORMANCE.md · "
               "docs/safety/THREAT-MODEL.md §3.7")

    # 9 安全 vs 可用
    s = _blank(prs)
    _title(s, "「门控是不是只会拒绝？」—— 数据回答")
    _table(s, Inches(0.8), Inches(1.9), Inches(11.7), [
        ["方法", "错误执行率", "被拦比例", "误拦率", "可执行覆盖"],
        ["关掉 cross-check", "60.0%", "0%", "0%", "100%"],
        ["我们的完整版", "0.0%", "100%", "0.0%", "40.0%"],
    ], col_widths=[2, 1, 1, 1, 1], size=15)
    _text(s, Inches(0.8), Inches(3.6), Inches(11.7), Inches(3.0),
          [[("两件事同时成立：该拦的 36 条全拦住了，24 条正确答案一条都没误伤。",
             {"size": 18, "bold": True})],
           [("", {"size": 8})],
           [("代价我们明说：覆盖率从 100% 降到 40% —— 这是这个机制的定价，不是缺陷。",
             {"size": 17})],
           [("一个 100% 覆盖但 60% 是错答案的系统，那个 100% 是假的。",
             {"size": 17, "color": ACCENT, "bold": True})]])
    _kicker(s, "python tools/safety_utility.py · docs/safety/SAFETY-UTILITY.md")

    # 10 复用
    s = _blank(prs)
    _title(s, "别的鸿蒙应用能用：一行依赖")
    _text(s, Inches(0.8), Inches(2.0), Inches(11.7), Inches(4.0),
          [[("协议打包成 HarmonyOS 共享包 @ohcobid/framework。", {"size": 19})],
           [("", {"size": 8})],
           [("仓库里有一个独立工程 ohos-app-reuse-fixture 作为样例 —— 包名故意不同，"
             "写一行 file: 依赖就接了进去。", {"size": 17})],
           [("", {"size": 8})],
           [("覆盖 9 个 OpenHarmony 子系统、18 个 API，全部运行级验证。",
             {"size": 18, "bold": True})]])
    _kicker(s, "docs/README.md · ohos-app-reuse-fixture/")

    # 11 双设备
    s = _blank(prs)
    _title(s, "真实双设备：设备自己发起连接，diff_count = 0")
    _text(s, Inches(0.8), Inches(1.9), Inches(11.7), Inches(4.4),
          [[("设备 A(5555)  connect(\"10.0.2.2\", 29532) → hdc fport → 设备 B(5557)",
             {"size": 17})],
           [("", {"size": 8})],
           [("是设备 A 自己发起、拿回 B 算的结果；与一份独立 Python 验算逐项比对，diff_count = 0。",
             {"size": 17})],
           [("", {"size": 8})],
           [("边界必须一起说：这是「真实双设备 + 设备发起的 TCP 直连」，",
             {"size": 16, "color": MUTED})],
           [("不是「鸿蒙分布式软总线跨设备」—— 两台模拟器各自 NAT（都 10.0.2.15），"
             "组播过不去。", {"size": 16, "color": MUTED})]])
    _kicker(s, "docs/process/3B-DEVICE-INITIATED-P2P.md · results/device-initiated-p2p.json")

    # 12 边界
    s = _blank(prs)
    _title(s, "边界：没做到什么，换什么条件能破")
    _table(s, Inches(0.8), Inches(1.8), Inches(11.7), [
        ["没做到", "原因（实测）", "换什么能破"],
        ["DSoftBus 会话", "两台模拟器各自 NAT，组播过不去；无桥接选项", "真机，或支持桥接的环境"],
        ["目标版本 6.0.0.1", "实测在 7.0.0.105 / API 26", "换目标镜像"],
        ["设备侧跑真实 LLM", "网络通（HTTPS 401/170ms），缺密钥；密钥不能进 HAP", "代理架构 + 密钥托管"],
        ["真机部署", "没有设备", "需要硬件"],
    ], col_widths=[1.2, 2, 1.3], size=13)
    _kicker(s, "docs/architecture/NATIVE-LAYER.md · docs/safety/THREAT-MODEL.md")

    # 12.5 真机会多验证什么
    s = _blank(prs)
    _title(s, "给一台真机，会多验证出什么？",
           "8 条逐条对照：我们的替代证据 / 真机会额外带来什么 / 对结论的影响")
    _table(s, Inches(0.7), Inches(1.9), Inches(11.9), [
        ["", "真机会做的验证", "我们的替代证据", "对结论的影响"],
        ["1", "App 能编能装能跑", "模拟器 + 6 入口真实触摸 + 5 张截图", "不影响"],
        ["2", "原生 C 真在设备执行", "设备日志 22,599 帧/秒", "不影响"],
        ["3", "DSoftBus 会话", "**没有替代**", "**改变结论**"],
        ["4", "真实 deviceId", "占位符 PHONE-001", "**无法验证**"],
        ["5", "HUKS 保存密钥", "内存 + 轮换与代次", "部署等级更低"],
        ["6", "服务卡片渲染", "**做不了**", "**缺功能**"],
        ["7", "耗电 / 发热", "没测", "**不主张**"],
        ["8", "权限弹窗", "装机运行有记录", "不影响"],
    ], col_widths=[0.4, 2.6, 3.6, 1.8], size=12)
    _text(s, Inches(0.7), Inches(5.45), Inches(11.9), Inches(1.6),
          [[("1 / 2 / 8 只把绝对值换成真实硬件上的数值，结论形状不变；"
             "5 / 7 提高的是我们**没有主张**的指标；", {"size": 15})],
           [("3 / 4 / 6 会改变结论 —— **这三条我们登记为缺口，不藏在「不重要」里**。",
             {"size": 16, "color": ACCENT, "bold": True})]])
    _kicker(s, "docs/device/DEVICE-GAP-LEDGER.md")

    # 13 现场能跑
    s = _blank(prs)
    _title(s, "这些现在就能当场跑", "不用联网，不用等模型，秒级出结果")
    _text(s, Inches(0.9), Inches(2.0), Inches(11.5), Inches(3.6),
          [[("python tools/demo_live.py --answer '<你给的答案>'", {"size": 20, "bold": True})],
           [("你给一个答案，它当场告诉你能不能锁、为什么。", {"size": 16, "color": MUTED})],
           [("", {"size": 10})],
           [("python tools/demo_secure.py", {"size": 20, "bold": True})],
           [("篡改 / 重放 / 冒充 / 洪泛 —— 四种攻击在开启安全层之后被挡住。",
             {"size": 16, "color": MUTED})]])
    _kicker(s, "docs/process/prep/LIVE-DEMO.md")

    # 14 收尾
    s = _blank(prs)
    _text(s, Inches(0.9), Inches(2.4), Inches(11.5), Inches(2.6),
          [[("把「谁有权决定可以执行」", {"size": 34, "bold": True})],
           [("做成协议，做进鸿蒙。", {"size": 34, "bold": True, "color": ACCENT})]],
          spacing=1.3)
    _text(s, Inches(0.9), Inches(5.2), Inches(11.5), Inches(0.8),
          "9 子系统 / 18 API · 2,941 行 C · 1,713 状态形式化 · 对抗测试 100%/0%/0%",
          size=15, color=MUTED)
    return prs


def main(argv: list[str]) -> int:
    out = OUT
    for i, a in enumerate(argv):
        if a == "--out" and i + 1 < len(argv):
            out = Path(argv[i + 1])
    prs = build()
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(out)
    print(f"  ✓ 已生成 {out.relative_to(ROOT)}（{len(prs.slides)} 页）")
    print()
    print("  ⚠️ **这份是「内容可以直接抄」的稿子，不是「可以直接交」的稿子。**")
    print("     · 没有套官方模板的视觉样式（模板在腾讯文档，版式要人工套）")
    print("     · 没有配图（图在 docs/assets/ 与 docs/evidence/，放哪张是设计决定）")
    print("     · 页数不一定和官方模板一致（要按它的固定节重排）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

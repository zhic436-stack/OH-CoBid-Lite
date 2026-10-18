# -*- coding: utf-8 -*-
"""OH-CoBid-Lite 演示片 · Manim 版（100BPM / 目标 45.8s）。

与之前手写 PIL 拼帧的根本区别：这里用的是 Manim 的矢量对象与动画系统
（Create / FadeIn / Transform / MoveAlongPath / Indicate / Circumscribe / Camera 运动），
所以每一段都是"真动画"，不是"换一张图"。

渲染：
  python -m manim -qh --fps 30 --format mp4 make_film_manim.py OhCobidFilm
"""
from manim import *
import numpy as np

BEAT = 0.6          # 100 BPM
BAR = 2.4

CYAN_C = "#56D6FF"
LIME_C = "#C4F578"
VIOL_C = "#9680FF"
AMBER_C = "#FFBA5C"
RED_C = "#FF6878"
DIM_C = "#929EBE"
INK_C = "#EEF2FF"

config.background_color = "#090C1A"


class OhCobidFilm(MovingCameraScene):
    SPEED = 1.66          # 27.56s -> 约 45.8s（与音轨对齐）

    def play(self, *args, **kwargs):
        if "run_time" in kwargs:
            kwargs["run_time"] = kwargs["run_time"] * self.SPEED
        return super().play(*args, **kwargs)
    def construct(self):
        self.camera.background_color = "#090C1A"
        self.act_title()
        self.act_convergence()
        self.act_gate()
        self.act_matrix()
        self.act_numbers()
        self.act_close()

    # ---------- 工具 ----------
    def txt(self, s, size=48, color=INK_C, weight=BOLD):
        return Text(s, font="Microsoft YaHei", font_size=size, color=color, weight=weight)

    def reset_cam(self):
        self.camera.frame.set_width(config.frame_width).move_to(ORIGIN)

    def beat_grid_bg(self):
        lines = VGroup()
        for x in range(-7, 8):
            lines.add(Line([x, -4.5, 0], [x, 4.5, 0], stroke_width=1, color="#141833"))
        for y in range(-4, 5):
            lines.add(Line([-8, y, 0], [8, y, 0], stroke_width=1, color="#141833"))
        # 网格持续缓慢漂移（让画面永不静止）
        lines.add_updater(lambda m, dt: m.shift(RIGHT * 0.10 * dt))
        # 三个光点绕中心缓慢公转 + 呼吸
        dots = VGroup()
        for i, col in enumerate([CYAN_C, LIME_C, VIOL_C]):
            d = Dot(radius=0.055, color=col).move_to(
                [2.6 * np.cos(i * 2 * PI / 3), 1.5 * np.sin(i * 2 * PI / 3), 0])
            d.set_opacity(0.75)
            dots.add(d)
        ring = VGroup(dots)
        ring.add_updater(lambda m, dt: m.rotate(0.20 * dt, about_point=ORIGIN))
        dots.add_updater(lambda m, dt: m.set_opacity(0.55 + 0.35 * abs(np.sin(m.get_center()[0] * 0.6))))
        g = VGroup(lines, ring)
        self._bg_group = g
        return g

    # ---------- 1 开场 ----------
    def act_title(self):
        bg = self.beat_grid_bg()
        self.add(bg)
        title = self.txt("OH-CoBid-Lite", 96, INK_C)
        sub = self.txt("让每一次反对，都带上证据", 40, CYAN_C, NORMAL)
        chips = VGroup(*[
            self.txt(s, 22, col, NORMAL)
            for s, col in [("16 项工程硬点", CYAN_C), ("3 个机制创新", LIME_C),
                           ("24 项闭包审计", VIOL_C), ("709 项测试", AMBER_C)]
        ]).arrange(RIGHT, buff=0.5).next_to(title, DOWN, buff=1.6)

        self.play(Write(title), run_time=1.2 * BEAT)
        self.play(FadeIn(sub, shift=UP * 0.3), run_time=0.9 * BEAT)
        self.play(LaggedStart(*[FadeIn(c, shift=UP * 0.2) for c in chips], lag_ratio=0.15),
                  run_time=1.5 * BEAT)
        self.play(Circumscribe(title, color=CYAN_C, run_time=0.8 * BEAT))
        self.play(FadeOut(VGroup(title, sub, chips), shift=UP * 0.5), run_time=0.9 * BEAT)
        self.play(FadeOut(bg), run_time=0.4)

    # ---------- 2 三光点趋同 ----------
    def act_convergence(self):
        self.reset_cam()
        bg = self.beat_grid_bg()
        self.add(bg)
        labels = [self.txt(k, 30, CYAN_C) for k in ("Agent A", "Agent B", "Agent C")]
        angs = [-PI / 2, PI / 6, 5 * PI / 6]
        starts = [np.array([3.4 * np.cos(a), 3.4 * np.sin(a), 0]) for a in angs]
        dots = VGroup(*[Dot(p, radius=0.16, color=CYAN_C) for p in starts])
        for d, l in zip(dots, labels):
            l.next_to(d, UP, buff=0.18)
        self.play(LaggedStart(*[GrowFromCenter(d) for d in dots], lag_ratio=0.2),
                  *[FadeIn(l) for l in labels], run_time=1.2 * BEAT)

        # 三个光点收拢成一点（趋同）
        center = ORIGIN
        self.play(*[d.animate.move_to(center) for d in dots],
                  *[l.animate.set_color(DIM_C) for l in labels],
                  run_time=3.0 * BEAT, rate_func=smooth)
        flash = Flash(center, color=AMBER_C, line_length=0.6, num_lines=18, flash_radius=1.2)
        merged = Dot(center, radius=0.26, color=AMBER_C)
        self.play(FadeOut(VGroup(*dots, *labels)), FadeIn(merged), run_time=0.8 * BEAT)
        self.play(flash, run_time=0.6 * BEAT)
        cap = self.txt("三个 AI 一起讨论，最后都说一样的话", 42, INK_C).to_edge(DOWN, buff=1.2)
        self.play(FadeIn(cap, shift=UP * 0.3), run_time=1.0 * BEAT)
        self.wait(1.2 * BEAT)
        self.play(FadeOut(VGroup(merged, cap, bg)), run_time=0.8 * BEAT)

    # ---------- 3 异议撞门 ----------
    def act_gate(self):
        self.reset_cam()
        bg = self.beat_grid_bg()
        self.add(bg)
        gate = RoundedRectangle(width=2.6, height=4.2, corner_radius=0.18,
                                stroke_color=AMBER_C, stroke_width=4,
                                fill_color="#12162A", fill_opacity=0.85)
        gate.to_edge(RIGHT, buff=2.2)
        lock = Circle(radius=0.34, color=AMBER_C, stroke_width=5).move_to(gate.get_center())
        lock_lbl = self.txt("锁", 26, AMBER_C).move_to(lock)
        gate_lbl = self.txt("执行门", 26, DIM_C).next_to(gate, UP, buff=0.3)
        self.play(Create(gate), GrowFromCenter(lock), FadeIn(lock_lbl, gate_lbl), run_time=1.4 * BEAT)

        obj = Dot(LEFT * 6.0, radius=0.18, color=AMBER_C)
        trail = TracedPath(obj.get_center, stroke_color=AMBER_C, stroke_width=5, stroke_opacity=0.7)
        obj_lbl = self.txt("异议", 24, AMBER_C).next_to(obj, DOWN, buff=0.22)
        self.play(FadeIn(obj, obj_lbl), Create(trail), run_time=0.5 * BEAT)
        # 镜头随异议推进微微推近
        self.play(self.camera.frame.animate.set_width(self.camera.frame.get_width() * 0.88).move_to(ORIGIN),
                  run_time=1.2 * BEAT)
        self.play(obj.animate.move_to(lock.get_left() + LEFT * 0.2), run_time=2.2 * BEAT, rate_func=rush_into)

        # 撞门：门震颤 + 锁转红
        hit_txt = self.txt("缺少证据", 40, INK_C).next_to(gate, LEFT, buff=1.6).shift(DOWN * 0.5)
        hit_txt2 = self.txt("就拦住", 66, RED_C).next_to(hit_txt, DOWN, buff=0.35)
        self.play(
            gate.animate.shift(RIGHT * 0.18).shift(LEFT * 0.18).set_stroke(color=RED_C),
            lock.animate.set_color(RED_C),
            FadeOut(obj, obj_lbl), FadeIn(hit_txt), FadeIn(hit_txt2, scale=1.4),
            run_time=1.2 * BEAT,
        )
        # 撞门：整屏震动
        shaker = Group(*self.mobjects)
        self.play(shaker.animate.shift(RIGHT * 0.12), run_time=0.12)
        self.play(shaker.animate.shift(LEFT * 0.24), run_time=0.12)
        self.play(shaker.animate.shift(RIGHT * 0.12), run_time=0.12)
        # 三行信息（补信息密度）
        info = VGroup(
            self.txt("证据缺失", 22, AMBER_C),
            self.txt("规则拒绝执行", 22, RED_C),
            self.txt("拒绝理由写入审计", 22, DIM_C),
        ).arrange(DOWN, aligned_edge=LEFT, buff=0.22).to_corner(DL, buff=0.7)
        self.play(LaggedStart(*[FadeIn(x, shift=RIGHT * 0.3) for x in info], lag_ratio=0.2),
                  run_time=1.4 * BEAT)
        self.play(Circumscribe(hit_txt2, color=RED_C, run_time=0.8 * BEAT))
        self.wait(1.0 * BEAT)
        self.reset_cam()
        self.play(*[FadeOut(m) for m in (gate, lock, lock_lbl, gate_lbl, trail, hit_txt, hit_txt2, info, bg)],
                  run_time=0.8 * BEAT)

    # ---------- 4 16 硬点矩阵（同屏多动画联动）----------
    def act_matrix(self):
        self.reset_cam()
        bg = self.beat_grid_bg()
        self.add(bg)
        title = self.txt("16 项工程硬点，铺在一屏里", 38, INK_C).to_edge(UP, buff=0.5)
        self.play(FadeIn(title), run_time=0.8 * BEAT)

        data = [("状态机", "确定性"), ("租约", "超时回收"), ("资源锁", "独占排队"), ("崩溃恢复", "安全续跑"),
                ("fail-closed", "副作用不明即拒"), ("能力契约", "角色受限"), ("证据门控", "无证据不生效"), ("盲批判定", "不看别人"),
                ("异构家族", "强制不同"), ("权限分离", "两把钥匙"), ("双层审计", "契约+闭包"), ("计量纪律", "unknown 即 unknown"),
                ("指纹锁", "run 唯一"), ("协议抽象", "换传输不改"), ("离线契约", "无绑定也验"), ("单一终态", "只提交一次")]
        colors = [CYAN_C, VIOL_C, LIME_C, AMBER_C]
        chips = VGroup()
        for i, (k, note) in enumerate(data):
            c = colors[i % 4]
            box = RoundedRectangle(width=2.9, height=1.05, corner_radius=0.12,
                                   stroke_color=c, stroke_width=2.5,
                                   fill_color="#12162A", fill_opacity=0.9)
            t1 = Text(k, font="Microsoft YaHei", font_size=24, color=c, weight=BOLD)
            t2 = Text(note, font="Microsoft YaHei", font_size=16, color=DIM_C)
            g = VGroup(box, VGroup(t1, t2).arrange(DOWN, buff=0.1).move_to(box.get_center()))
            chips.add(g)
        chips.arrange_in_grid(rows=4, cols=4, buff=(0.22, 0.22)).move_to(ORIGIN).shift(DOWN * 0.25)

        self.play(LaggedStart(*[FadeIn(c, scale=0.86, shift=UP * 0.25) for c in chips],
                              lag_ratio=0.08, run_time=3.4 * BEAT))
        # 联动：相邻芯片之间闪线 + 轮播高亮（同屏多动画一起动）
        links = VGroup()
        for r in range(4):
            for c in range(4):
                i = r * 4 + c
                if c < 3:
                    links.add(Line(chips[i].get_right(), chips[i + 1].get_left(),
                                   stroke_width=2, color=LIME_C, stroke_opacity=0.0))
                if r < 3:
                    links.add(Line(chips[i].get_bottom(), chips[i + 4].get_top(),
                                   stroke_width=2, color=CYAN_C, stroke_opacity=0.0))
        self.add(links)
        # 行波脉动：16 块按位置相位错开，永远在呼吸（治"死板"）
        for i, ch in enumerate(chips):
            ph0 = (i % 4) * 0.7 + (i // 4) * 0.35
            ch.add_updater(lambda m, dt, p=ph0: m.set_opacity(0.72 + 0.28 * abs(np.sin(p + self.renderer.time * 2.2))))
        # 连线闪光与脉动同时进行（并行动画，不是串行）
        self.play(LaggedStart(*[ShowPassingFlash(l.copy().set_stroke(width=3), time_width=0.6) for l in links],
                              lag_ratio=0.02, run_time=2.2 * BEAT),
                  *[Indicate(ch, color=colors[i % 4], scale_factor=1.06) for i, ch in enumerate(chips[:4])],
                  run_time=2.2 * BEAT)
        for k in range(4):
            idx = (k * 4) % 16
            self.play(Indicate(chips[idx], color=colors[idx % 4], scale_factor=1.1), run_time=0.7 * BEAT)
        self.play(FadeOut(VGroup(chips, links, title, bg)), run_time=0.9 * BEAT)

    # ---------- 5 数字 ----------
    def act_numbers(self):
        self.reset_cam()
        bg = self.beat_grid_bg()
        self.add(bg)
        items = [("24/24", "闭包审计全过", CYAN_C), ("709", "测试通过", LIME_C),
                 ("808", "跨节点字节", VIOL_C), ("1/4.3", "token 更省", AMBER_C)]
        group = VGroup()
        for num, lab, c in items:
            n = Text(num, font="Microsoft YaHei", font_size=92, color=c, weight=BOLD)
            l = Text(lab, font="Microsoft YaHei", font_size=22, color=DIM_C)
            group.add(VGroup(n, l).arrange(DOWN, buff=0.25))
        group.arrange(RIGHT, buff=1.6).move_to(ORIGIN)
        self.play(LaggedStart(*[FadeIn(g, scale=1.3) for g in group], lag_ratio=0.2),
                  run_time=2.4 * BEAT)
        self.play(LaggedStart(*[Indicate(g[0], color=WHITE, scale_factor=1.08) for g in group],
                              lag_ratio=0.2, run_time=1.6 * BEAT))
        note = self.txt("全部来自真实运行，不是估算", 26, DIM_C).to_edge(DOWN, buff=1.0)
        self.play(FadeIn(note), run_time=0.8 * BEAT)
        self.wait(1.0 * BEAT)
        self.play(FadeOut(VGroup(group, note, bg)), run_time=0.8 * BEAT)

    # ---------- 6 收尾 ----------
    def act_close(self):
        self.reset_cam()
        bg = self.beat_grid_bg()
        self.add(bg)
        t1 = self.txt("OH-CoBid-Lite", 80, INK_C)
        t2 = self.txt("把「谁有权决定可以执行」工程化", 40, CYAN_C, NORMAL)
        t3 = self.txt("16 项硬点 · 证据门控 · 权限分离 · 24 项闭包审计", 24, DIM_C, NORMAL)
        VGroup(t1, t2, t3).arrange(DOWN, buff=0.55).move_to(ORIGIN)
        self.play(self.camera.frame.animate.set_width(config.frame_width), run_time=1.2 * BEAT)
        self.play(Write(t1), run_time=1.0 * BEAT)
        self.play(FadeIn(t2, shift=UP * 0.25), run_time=0.9 * BEAT)
        self.play(FadeIn(t3), run_time=0.8 * BEAT)
        self.play(Circumscribe(t1, color=CYAN_C, run_time=0.9 * BEAT))
        self.wait(1.4 * BEAT)
        self.play(FadeOut(VGroup(t1, t2, t3, bg)), run_time=0.9 * BEAT)

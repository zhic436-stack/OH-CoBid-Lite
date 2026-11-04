"""RC1 视觉修复 + 重渲染（基于实际 contact sheet 观感发现的问题）。

修：①内容垂直居中（消除底部 60% 空白）②正文/标题字号放大到投影可读
③BOUNDARY 条改为可见色带。只改 presentation HTML/deck 生成样式，不动任何事实内容。
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

RC1 = os.path.join(HERE, "competition-delivery", "package-rc1")
RENDER = os.path.join(RC1, "presentation", "rendered")
HTML = os.path.join(RC1, "presentation", "CoBid-Competition-Presentation-V1.html")
BOUND = "面向 OpenHarmony 场景设计并完成适配层工程探索；native 端到端执行尚未被证明"

CSS = """<style>
*{box-sizing:border-box}
html,body{margin:0;background:#12161D;color:#E6EDF3;
  font-family:"Segoe UI","Microsoft YaHei",sans-serif}
.s{width:100%;min-height:900px;height:900px;padding:72px 96px 148px;
  display:flex;flex-direction:column;justify-content:center;
  border-bottom:1px solid #243040;position:relative}
h1{font-size:62px;line-height:1.15;margin:0 0 22px;font-weight:700;letter-spacing:-.5px}
.m{font-size:34px;line-height:1.35;color:#2F81F7;margin:0 0 40px;font-weight:600}
ul{margin:0;padding:0}
li{font-size:28px;line-height:1.5;margin:16px 0;list-style:none;padding-left:34px;
  position:relative}
li:before{content:"";position:absolute;left:0;top:14px;width:16px;height:4px;
  background:#4E6A82;border-radius:2px}
.b{position:absolute;left:0;right:0;bottom:0;padding:16px 96px;background:#1B2230;
  border-top:2px solid #F0B429;color:#C9D1D9;font-size:19px;letter-spacing:.2px}
.n{position:absolute;right:40px;bottom:64px;color:#6E7681;font-size:16px}
.note{color:#7D8590;font-size:20px;margin-top:26px}
</style>"""


def main():
    full = open(HTML, encoding="utf-8").read()
    body = full.split("<body>", 1)[1] if "<body>" in full else full
    head = ('<!DOCTYPE html><html><head><meta charset="utf-8">'
            '<title>CoBid Presentation V1</title>' + CSS + "</head><body>")
    secs = re.findall(r'<section class="s">.*?</section>', body, re.S)
    new = []
    for i, s in enumerate(secs, 1):
        s = re.sub(r'<div class="b">BOUNDARY · [^<]*</div>',
                   '<div class="b">BOUNDARY · %s</div>' % BOUND, s)
        new.append(s)
    out = head + "".join(new) + "</body></html>"
    open(HTML, "w", encoding="utf-8", newline="\n").write(out)

    # 逐页重渲染
    exe = next((c for c in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")
                if os.path.exists(c)), None)
    if not exe:
        print(json.dumps({"render": "BLOCKED"}))
        return 2
    ok = 0
    for n in range(1, len(new) + 1):
        out_png = os.path.join(RENDER, "slide-%02d.png" % n)
        tmp = os.path.join(RENDER, "_t%02d.html" % n)
        open(tmp, "w", encoding="utf-8").write(head + new[n - 1] + "</body></html>")
        subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                        "--window-size=1600,900", "--screenshot=" + out_png,
                        "file:///" + tmp.replace("\\", "/")],
                       capture_output=True, timeout=90)
        if os.path.exists(out_png) and os.path.getsize(out_png) > 5000:
            ok += 1
        try:
            os.remove(tmp)
        except OSError:
            pass
    # contact sheet
    try:
        from PIL import Image
        ims = [Image.open(os.path.join(RENDER, "slide-%02d.png" % n))
               for n in range(1, len(new) + 1)]
        tw, th, cols = 480, 270, 3
        rows = (len(ims) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * tw + 20, rows * th + 20), "#0E1117")
        for i, im in enumerate(ims):
            sheet.paste(im.resize((tw, th)), (10 + (i % cols) * tw, 10 + (i // cols) * th))
        sheet.save(os.path.join(RENDER, "contact-sheet.png"))
    except Exception as e:                                        # noqa: BLE001
        print("sheet error", e)
    # 记录修复
    p = os.path.join(RC1, "internal-validation", "rc1-visual-fixes.json")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump({"fix_round": 1, "renderer": exe, "slides_rerendered": ok,
               "observed_problems_from_contact_sheet": [
                   "每页底部约 60% 空白（内容顶部对齐、未垂直居中）",
                   "正文字号偏小，投影下几米外不可读",
                   "BOUNDARY 条为灰细字，几乎不可读"],
               "fixes": ["min-height/height=900 + flex 垂直居中",
                         "h1 62px / .m 34px / li 28px（原 40/21/19）",
                         "BOUNDARY 改为 #1B2230 实底 + amber 上边框 + 19px #C9D1D9"],
               "content_changed": False},
              open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps({"slides_rerendered": ok, "contact_sheet": os.path.join(RENDER, "contact-sheet.png")},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

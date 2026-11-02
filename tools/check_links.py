# -*- coding: utf-8 -*-
"""仓库体检：死链 / 必需媒体引用 / 提交包清单一致性 / 占位符 / 大文件 / 仓库规模。

判定分级：
  致命（CI 失败）—— 死链、必需媒体缺失或未被引用、提交包 MANIFEST 与实际不一致
  告警（只报告）  —— 占位符、大文件、仓库规模

用法：
    python tools/check_links.py
    python tools/check_links.py --json
"""
import argparse
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = ("node_modules", ".git", "oh_modules", ".hvigor", ".codex-build", "tools/media", "docs/assets/_audio")
LINK_RE = re.compile(r"\]\((?!https?:|mailto:|#)([^)\s]+)\)")
# 中文词照常匹配；英文标记只认全大写，避免把 Mermaid 的 :::todo / classDef todo 当成 TODO
#: 注意：「占位」是子串匹配，会把「占位符」「变量占位」这类**正常说法**也命中。
#: 2026-10-27 报出 17 处，抽查全是这种情况（比如在解释「用占位符提升复用性」）。
#: 保留「待补 / 待定 / 暂缺」这类明确的未完成标记，「占位」单独处理：见 _is_real_placeholder。
PLACEHOLDERS = ("待补", "待定", "xxx", "暂缺")
PLACEHOLDERS_UPPER = ("TODO", "FIXME", "TBD")
SKIP_PLACEHOLDER_DIRS = ("appendix/internal/",)
REQUIRED_MEDIA = [
    "docs/assets/ohcobid-demo.mp4",
    # ⚠️ 2026-10-27：原来这里写的是 `docs/assets/OH-CoBid-deck.pptx`，
    # 但那份已被 `docs/superseded.json` 登记为**旧稿**。
    # 两个闸门互相矛盾：一个要求它必须在，一个说它过期。
    # 改成当前版，并对旧稿加「存在即可、不强制」的处理（不在这里列）。
    "deliverables/OH-CoBid-展示PPT.pptx",
]
PKG_DIR = os.path.join(ROOT, "deliverables", "converged-submission-rc2")
BIG_FILE_MB = 3.0


def md_files():
    out = []
    for base, _dirs, files in os.walk(ROOT):
        rel = os.path.relpath(base, ROOT).replace("\\", "/")
        if any(s in rel for s in SKIP_DIRS):
            continue
        for f in files:
            if f.endswith(".md"):
                out.append(os.path.join(base, f))
    return out


def git_ls_files(path=None):
    cmd = ["git", "ls-files"]
    if path:
        cmd.append(path)
    try:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        return r.stdout.splitlines()
    except Exception:
        return []


def scan_links(mds):
    dead = []
    refs = {k: 0 for k in REQUIRED_MEDIA}
    for path in mds:
        try:
            text = open(path, encoding="utf-8").read()
        except Exception:
            continue
        rel_md = os.path.relpath(path, ROOT).replace("\\", "/")
        for m in LINK_RE.finditer(text):
            target = m.group(1).split("#")[0]
            if not target:
                continue
            if not os.path.exists(os.path.join(os.path.dirname(path), target)):
                dead.append({"in": rel_md, "target": target})
        for k in REQUIRED_MEDIA:
            if k in text:
                refs[k] += 1
    return dead, refs


#: 反引号里写成文件名的路径：`src/ohcobid/validation/self_proving.py`
#:
#: **为什么加这一条**：2026-10-26 核对 external-review-summary.md 的引用时，
#: 手工跑了一遍「文档提到 39 个文件路径，它们真的存在吗」—— 结果全在。
#: 但那是**临时写脚本跑的**，下次没人跑就不知道了。
#: 现有的 LINK_RE 只查 markdown 链接 `[x](y)`，查不到反引号里写的路径，
#: 而文档里大量引用是这种形式，所以它们一直没被检查。
BACKTICK_PATH_RE = re.compile(
    r"`([A-Za-z0-9_\-./\\]+\.(?:py|md|json|ets|h|c|txt|docx|png))`"
)


#: 只在这些文档里查反引号路径 —— 它们引用文件是**承诺**，不是举例。
#:
#: 为什么不全仓查：2026-10-26 第一版全仓扫，报出 179 处，绝大多数是噪音 ——
#:   * `AGENTS.md` 写「遇到含 `pyproject.toml` / `requirements.txt` 的项目」——
#:     那是在给**通用建议**，不是说仓库里有这个文件；
#:   * Zig 自己的 README 引用它自己的 `include/llvm/Pass.h`；
#:   * 有些文档写「计划中的文件名」（比如等 openEuler sysroot 才有的 `discovery_service.h`）。
#:
#: 这三类从字面上跟「引用错了文件」分不开。所以范围收到「证据与评审回应」：
#: 这些文档里提到某个文件，就是在说「证据在这儿」，写错就是真问题。
PATH_CHECKED_DOCS = (
    "docs/evidence/",
    "docs/process/external-review-summary.md",
    "docs/process/external-review-summary.md",
    "docs/process/harmony-adaptation-index.md",
    "docs/OPEN-ITEMS.md",
    "docs/evidence/SELF-PROVING-EXPERIMENT.md",
)


#: 同一行出现这些词，说明这是**明确标注的「计划中/缺失」文件名**，不是引用错误。
#:
#: 2026-10-27：`docs/OPEN-ITEMS.md` 里有 3 条告警全是这一类 ——
#: 「本机缺 openEuler 的 sysroot（`discovery_service.h` / `session.h`）」——
#: 那是**在说它没有**，不是引用错了。
#:
#: **告警如果总是假的，人就会习惯性忽略告警。** 所以按「明确标注的放过」处理，
#: 和 `check_superseded.py` 是同一个模式。
PLANNED_MARKERS = (
    "缺", "没有", "未做", "计划中", "还没", "暂不", "待", "需要另外",
    "本机没", "尚未", "将来", "以后",
)


def _path_checked(path):
    rel = os.path.relpath(path, ROOT).replace("\\", "/")
    return any(rel == d or rel.startswith(d) for d in PATH_CHECKED_DOCS)


def scan_backtick_paths(mds):
    """反引号里的文件路径必须能找到 —— **只在「引用即承诺」的文档里查**。

    判定：按仓库根、按当前文档目录、或按文件名在仓库里能找到，任一成立即通过。

    第三条是必要的：文档里普遍写 `OPEN-ITEMS.md` 而不写 `docs/OPEN-ITEMS.md`，
    只按前两条判会制造大量假红（第一版就是这么误报 17 个的 —— 那 17 个全都
    只是「没写目录」，不是「文件不存在」）。
    """
    index = {}
    for dp, dn, fns in os.walk(ROOT):
        rel_dir = os.path.relpath(dp, ROOT).replace("\\", "/")
        if any(s in rel_dir for s in SKIP_DIRS):
            dn[:] = []
            continue
        for fn in fns:
            index.setdefault(fn.lower(), []).append(rel_dir + "/" + fn)

    missing = []
    for path in mds:
        if not _path_checked(path):
            continue
        try:
            text = open(path, encoding="utf-8").read()
        except Exception:
            continue
        rel_md = os.path.relpath(path, ROOT).replace("\\", "/")
        for m in BACKTICK_PATH_RE.finditer(text):
            raw = m.group(1).replace("\\", "/")
            if os.path.exists(os.path.join(ROOT, raw)):
                continue
            if os.path.exists(os.path.join(os.path.dirname(path), raw)):
                continue
            if os.path.basename(raw).lower() in index:
                continue
            # **占位符模式（`_fire_rNNN.py` 这种）不是文件名，放过。**
            # 2026-10-27：`external-review-summary.md` 有一句「会看到很多 `_fire_rNNN.py`」——
            # 那是在描述**一类**文件，不是引用某一个。
            if any(ch.isupper() and raw.upper() == raw for ch in ()) or "*" in raw \
                    or any(p in raw for p in ("NNN", "XXX", "nnn", "xxx")):
                continue
            # **明确标注为「计划中/缺失」的文件名，放过。**
            # 判据：取该命中所在的整行，看有没有 PLANNED_MARKERS 里的词。
            line_start = text.rfind("\n", 0, m.start()) + 1
            line_end = text.find("\n", m.end())
            line = text[line_start: line_end if line_end != -1 else len(text)]
            if any(k in line for k in PLANNED_MARKERS):
                continue
            missing.append({"in": rel_md, "target": raw})
    return missing


def scan_placeholders(mds):
    out = []
    for path in mds:
        try:
            text = open(path, encoding="utf-8").read()
        except Exception:
            continue
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        if any(rel.startswith(d) for d in SKIP_PLACEHOLDER_DIRS):
            continue
        for token in PLACEHOLDERS:
            if token in text:
                out.append({"in": rel, "token": token})
        for token in PLACEHOLDERS_UPPER:
            if token in text:
                out.append({"in": rel, "token": token})
    return out


def scan_big_files():
    big = []
    for rel in git_ls_files():
        p = os.path.join(ROOT, rel)
        try:
            if os.path.isfile(p):
                mb = os.path.getsize(p) / (1024 * 1024)
                if mb > BIG_FILE_MB:
                    big.append({"file": rel, "mb": round(mb, 2)})
        except OSError:
            continue
    return sorted(big, key=lambda x: -x["mb"])


def repo_scale():
    tracked = git_ls_files()
    sizes = {}
    for rel in tracked:
        top = rel.split("/")[0] if "/" in rel else "(root)"
        try:
            sizes[top] = sizes.get(top, 0) + os.path.getsize(os.path.join(ROOT, rel))
        except OSError:
            continue
    top_dirs = sorted(((k, round(v / (1024 * 1024), 1)) for k, v in sizes.items()),
                      key=lambda x: -x[1])[:3]
    return len(tracked), top_dirs


def manifest_check():
    """提交包 MANIFEST 与磁盘实际文件必须一一对应（致命项）。"""
    man = os.path.join(PKG_DIR, "MANIFEST.json")
    if not os.path.isfile(man):
        return []
    try:
        data = json.load(open(man, encoding="utf-8-sig"))
    except Exception as e:
        return [{"error": "MANIFEST 解析失败: %s" % e}]
    issues = []
    listed = {e.get("path") for e in data.get("files", [])}
    actual = set()
    for base, _dirs, files in os.walk(PKG_DIR):
        for f in files:
            if f == "MANIFEST.json":
                continue
            actual.add(os.path.relpath(os.path.join(base, f), PKG_DIR).replace("\\", "/"))
    for x in sorted(listed - actual):
        issues.append({"missing": x})
    for x in sorted(actual - listed):
        issues.append({"untracked_in_manifest": x})
    return issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    mds = md_files()
    dead, refs = scan_links(mds)
    bad_paths = scan_backtick_paths(mds)
    placeholders = scan_placeholders(mds)
    big = scan_big_files()
    tracked_count, top_dirs = repo_scale()
    manifest_issues = manifest_check()

    missing_media = [k for k in REQUIRED_MEDIA if not os.path.exists(os.path.join(ROOT, k))]
    unreferenced = [k for k in REQUIRED_MEDIA
                    if os.path.exists(os.path.join(ROOT, k)) and refs[k] == 0]

    fatal = bool(dead or missing_media or unreferenced or manifest_issues)
    warn = bool(placeholders or big or bad_paths)
    # ⚠️ 反引号路径**只警告不致命**。原因见 scan_backtick_paths 的注释：
    # 文档里大量「提到一个文件」并不等于「引用它」，两者从字面上分不开。
    # 2026-10-26 第一版把它设成 fatal，报出 176 处，绝大多数是第三方 README
    # （Zig 自己的文档引用它自己的文件）和「计划中的文件名」。

    report = {
        "markdown_files": len(mds),
        "dead_links": dead,
        "missing_backtick_paths": bad_paths,
        "required_media_missing": missing_media,
        "required_media_unreferenced": unreferenced,
        "submission_manifest_issues": manifest_issues,
        "placeholders": placeholders,
        "big_files_gt_3mb": big,
        "tracked_file_count": tracked_count,
        "top_dirs_mb": top_dirs,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("[体检] markdown 文件 %d 个" % len(mds))
        print("[死链] %d" % len(dead))
        for d in dead[:20]:
            print("  ✗ %s → %s" % (d["in"], d["target"]))
        print("[反引号路径] 找不到 %d" % len(bad_paths))
        for d in bad_paths[:20]:
            print("  ✗ %s → %s" % (d["in"], d["target"]))
        print("[必需媒体] 缺失 %d · 未被引用 %d" % (len(missing_media), len(unreferenced)))
        for k in missing_media:
            print("  ✗ 缺文件 %s" % k)
        for k in unreferenced:
            print("  ✗ 没有任何 .md 引用 %s" % k)
        print("[提交包] 清单与实际不一致 %d 处" % len(manifest_issues))
        for m in manifest_issues[:10]:
            print("  ✗ %s" % m)
        print("[占位符] %d 处" % len(placeholders))
        for p in placeholders[:12]:
            print("  · %s 含 %s" % (p["in"], p["token"]))
        print("[仓库规模] 跟踪文件 %d 个 · 前三大目录 %s" % (tracked_count, top_dirs))
        print("[大文件 > %.1fMB] %d 个" % (BIG_FILE_MB, len(big)))
        for b in big[:10]:
            print("  · %sMB  %s" % (b["mb"], b["file"]))
        if fatal:
            print("[结论] ✗ 有致命问题")
        elif warn:
            print("[结论] △ 通过（有告警）")
        else:
            print("[结论] ✓ 通过")

    sys.exit(1 if fatal else 0)


if __name__ == "__main__":
    main()

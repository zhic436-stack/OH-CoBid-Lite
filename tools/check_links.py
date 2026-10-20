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
SKIP_DIRS = ("node_modules", ".git", "oh_modules", ".hvigor", "tools/media", "docs/assets/_audio")
LINK_RE = re.compile(r"\]\((?!https?:|mailto:|#)([^)\s]+)\)")
# 中文词照常匹配；英文标记只认全大写，避免把 Mermaid 的 :::todo / classDef todo 当成 TODO
PLACEHOLDERS = ("待补", "待定", "占位", "xxx", "暂缺")
PLACEHOLDERS_UPPER = ("TODO", "FIXME", "TBD")
SKIP_PLACEHOLDER_DIRS = ("appendix/internal/",)
REQUIRED_MEDIA = [
    "docs/assets/ohcobid-demo.mp4",
    "docs/assets/OH-CoBid-Lite-deck.pptx",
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
    placeholders = scan_placeholders(mds)
    big = scan_big_files()
    tracked_count, top_dirs = repo_scale()
    manifest_issues = manifest_check()

    missing_media = [k for k in REQUIRED_MEDIA if not os.path.exists(os.path.join(ROOT, k))]
    unreferenced = [k for k in REQUIRED_MEDIA
                    if os.path.exists(os.path.join(ROOT, k)) and refs[k] == 0]

    fatal = bool(dead or missing_media or unreferenced or manifest_issues)
    warn = bool(placeholders or big)

    report = {
        "markdown_files": len(mds),
        "dead_links": dead,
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

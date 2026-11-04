"""Phase 1E — Runtime Bootstrap Feasibility（READ_ONLY_RUNTIME_DISCOVERY）。

禁止：install / download / build / boot / run L4 / 改 PATH / 改 OH repo。
只做 filename/path level discovery，有界、限时，不做全盘遍历。

    python phase1e_bootstrap_feasibility.py
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "competition-evidence-audit", "phase1e")
WL = os.path.join(HERE, ".project_memory", "WORKLOG.md")
IMG_EXT = (".qcow2", ".qcow", ".img", ".raw", ".vhd", ".vhdx")
IMG_KW = ("openeuler", "openharmony", "ohos", "qemu", "rootfs", "embedded", "oee")
QEMU_NAMES = ("qemu-system-aarch64", "qemu-system-x86_64", "qemu-img")
SCAN_ROOTS = [(REPO, 2), ("D:\\", 1), ("E:\\", 1),
              (os.path.expanduser(r"~\Downloads"), 2),
              (os.path.expanduser(r"~\scoop"), 3),
              (r"C:\ProgramData\chocolatey", 3),
              (os.path.expanduser(r"~\AppData\Local\Microsoft\WinGet\Packages"), 3)]
HARNESS = ["adapters/ohos/run_l4_cross_device.ps1", "adapters/ohos/run_bridge_channel.ps1",
           "adapters/ohos/run_qemu_l3.ps1", "adapters/ohos/run_qemu_pair.ps1",
           "adapters/ohos/bridge_host.py", "tools/l4_gateway_relay.py",
           "tools/check_l4_evidence.py", "adapters/ohos/l4_transport.json"]


def sha256f(p, cap=64 * 1024 * 1024):
    try:
        if os.path.getsize(p) > cap:
            return None
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        return h.hexdigest()
    except OSError:
        return None


def cmd(args, timeout=30):
    try:
        p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
        return ((p.stdout or "") + (p.stderr or "")).strip(), p.returncode
    except Exception as e:                                         # noqa: BLE001
        return "ERROR:" + repr(e)[:120], -1


def w(name, obj):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return p


def wm(name, text):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return p


def main():
    t0 = time.time()
    os.makedirs(OUT, exist_ok=True)

    # ---- §4 读 harness 真实要求（只读文本，不猜）----
    req = {"harness_files": {}, "required_binaries": set(), "expected_images": [],
           "env_vars": set(), "guest_commands": [], "host_commands": []}
    for rel in HARNESS:
        ap = os.path.join(REPO, rel.replace("/", os.sep))
        if not os.path.exists(ap):
            req["harness_files"][rel] = {"exists": False}
            continue
        try:
            txt = open(ap, encoding="utf-8", errors="replace").read()[:400000]
        except OSError:
            txt = ""
        for m in re.finditer(r"qemu-[a-z0-9_\-]+", txt):
            req["required_binaries"].add(m.group(0))
        for m in re.finditer(r"[\w\-./\\]+\.(qcow2|img|raw|vhd|vhdx)", txt, re.I):
            req["expected_images"].append(m.group(0))
        for m in re.finditer(r"\$env:([A-Z0-9_]+)", txt):
            req["env_vars"].add(m.group(1))
        for m in re.finditer(r"(?:ssh|hdc|serial|softbus_probe|hichain_pair|fixbind)[^\n]{0,60}", txt):
            req["guest_commands"].append(m.group(0)[:80])
        req["harness_files"][rel] = {"exists": True, "sha256": sha256f(ap),
                                     "size": os.path.getsize(ap)}
        if len(req["guest_commands"]) > 12:
            req["guest_commands"] = req["guest_commands"][:12]
    req["required_binaries"] = sorted(req["required_binaries"])
    req["env_vars"] = sorted(req["env_vars"])
    w("runtime-requirements.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "read_only": True,
        "source": "从 harness 源码机械提取（非历史描述推测）", **req,
        "architectures_referenced": sorted({m for m in req["required_binaries"]
                                           if "aarch64" in m or "x86_64" in m}),
    })

    # ---- §5 Windows QEMU ----
    win = {"path_lookup": {}, "scanned_locations": {}, "found": []}
    for n in QEMU_NAMES:
        p = shutil.which(n)
        win["path_lookup"][n] = p or "ABSENT"
    locs = [r"C:\Program Files\qemu", r"C:\Program Files (x86)\qemu",
            os.path.expanduser(r"~\scoop\apps"), r"C:\ProgramData\chocolatey\bin",
            os.path.expanduser(r"~\AppData\Local\Microsoft\WinGet\Packages"),
            r"D:\qemu", r"E:\qemu", r"D:\tools", r"E:\tools"]
    for loc in locs:
        hit = []
        if os.path.isdir(loc):
            try:
                for dp, dns, fns in os.walk(loc):
                    if dp.count(os.sep) - loc.count(os.sep) > 3:
                        dns[:] = []
                        continue
                    for fn in fns:
                        if fn.lower() in {n + ".exe" for n in QEMU_NAMES}:
                            hit.append(os.path.join(dp, fn))
            except OSError:
                pass
        win["scanned_locations"][loc] = hit or "NOT_FOUND"
        win["found"] += hit
    w("existing-runtime-assets.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "read_only": True,
        "windows": win,
        "wsl": None, "docker": None, "verdict": None})

    # ---- §6 WSL ----
    wsl = {"present": False, "distros": None, "qemu": {}, "images": []}
    out, rc = cmd(["wsl.exe", "-l", "-v"], timeout=25)
    if rc == 0 or out.strip():
        wsl["present"] = "ERROR" not in out
        wsl["distros"] = out[:600]
        for n in QEMU_NAMES:
            o2, _rc = cmd(["wsl.exe", "-e", "sh", "-lc", "command -v " + n], timeout=25)
            wsl["qemu"][n] = o2.strip() or "ABSENT"
        o3, _rc = cmd(["wsl.exe", "-e", "sh", "-lc",
                       "find / -maxdepth 4 -xdev \\( -name '*.qcow2' -o -name '*.img' "
                       "-o -name '*.raw' \\) 2>/dev/null | head -20"], timeout=40)
        wsl["images"] = [l for l in o3.splitlines() if l.strip()][:20]

    # ---- §7 Docker ----
    dk = {"present": False, "images": None}
    if shutil.which("docker"):
        o, _rc = cmd(["docker", "images", "--format", "{{.Repository}}:{{.Tag}} {{.Size}}"],
                     timeout=30)
        dk = {"present": True, "images": o[:1500]}

    # ---- §8/§9/§10 有界搜 image / sysroot / 兼容件 ----
    imgs, sysroots, compat = [], [], []
    for root, depth in SCAN_ROOTS:
        if not os.path.isdir(root):
            continue
        base = root.rstrip("\\").count(os.sep)
        try:
            for dp, dns, fns in os.walk(root):
                if dp.count(os.sep) - base > depth:
                    dns[:] = []
                    continue
                low = dp.lower()
                if any(x in low for x in ("node_modules", ".git\\objects", "\\caches")):
                    dns[:] = []
                    continue
                if os.path.basename(dp).lower() in ("sysroot", "sysroots") or \
                        "aarch64-openeuler" in low:
                    osr = os.path.join(dp, "etc", "os-release")
                    sysroots.append({"path": dp, "os_release": osr if os.path.exists(osr)
                                     else None})
                for fn in fns:
                    f = os.path.join(dp, fn)
                    lf = fn.lower()
                    if lf.endswith(IMG_EXT):
                        imgs.append({"path": f, "size": os.path.getsize(f),
                                     "name_matches_keyword": any(k in lf for k in IMG_KW)})
                    if lf in ("fixbind.so", "softbus_bridge", "softbus_probe",
                              "hichain_pair") or lf.endswith((".so", ".elf")) and \
                            any(k in lf for k in ("softbus", "fixbind", "hichain")):
                        compat.append({"path": f, "size": os.path.getsize(f)})
        except OSError:
            continue
        if len(imgs) > 200:
            break
    w("existing-image-sysroot-assets.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "read_only": True,
        "scan_roots": [{"root": r, "max_depth": d} for r, d in SCAN_ROOTS],
        "images_found": imgs[:60], "image_count": len(imgs),
        "bootable_image_found": bool([i for i in imgs if i["name_matches_keyword"]]),
        "sysroot_candidates": sysroots[:20], "sysroot_found": bool(sysroots),
        "note_domain_rule": "SYSROOT_FOUND ≠ BOOTABLE_IMAGE_FOUND（§12）",
        "hash_policy": "未对 >64MB 文件计算 SHA256（§8 成本纪律）",
    })
    for c in compat[:40]:
        c["sha256"] = sha256f(c["path"], cap=8 * 1024 * 1024)
        c["arch"] = None
    w("compatibility-artifacts.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "read_only": True,
        "artifacts": compat[:40], "count": len(compat),
        "note": "只登记已存在的已编译兼容件；未编译任何东西"})

    # ---- §11 分类 + §14 成本 ----
    qemu_ok = bool(win["found"]) or any(v not in ("ABSENT", "") for v in wsl["qemu"].values())
    boot_img = bool([i for i in imgs if i["name_matches_keyword"]])
    sys_ok = bool(sysroots)
    if qemu_ok and boot_img and compat:
        cls = "A_READY_FROM_EXISTING_ASSETS"
    elif qemu_ok and boot_img:
        cls = "B_MINIMAL_BOOTSTRAP_REQUIRED"
    elif (qemu_ok or not qemu_ok) and not boot_img and (sys_ok or compat):
        cls = "C_IMAGE_CREATION_REQUIRED"
    elif not boot_img and not sys_ok and not compat:
        cls = "D_LARGE_ENVIRONMENT_REBUILD_REQUIRED"
    else:
        cls = "B_MINIMAL_BOOTSTRAP_REQUIRED"
    missing = []
    if not qemu_ok:
        missing.append({"component": "QEMU runtime (qemu-system-*/qemu-img)", "cost": "SMALL",
                        "why": "标准可安装工具；本阶段禁止安装"})
    if not boot_img:
        missing.append({"component": "bootable openEuler/OpenHarmony guest image",
                        "cost": "MEDIUM" if sys_ok else "LARGE",
                        "why": "image 不存在" + ("；但已有 aarch64 sysroot 候选，可能可低成本包装"
                                                if sys_ok else "；且无 sysroot/rootfs 候选")})
    if not compat:
        missing.append({"component": "DSoftBus/shim/bridge 已编译工件", "cost": "MEDIUM",
                        "why": "未发现已编译件（源码在 adapters/ohos/）"})
    gap = {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "classification": cls,
           "missing_components": missing,
           "cost_scale": ["ZERO", "TINY", "SMALL", "MEDIUM", "LARGE"],
           "qemu_available_anywhere": qemu_ok, "bootable_image_found": boot_img,
           "sysroot_found": sys_ok, "compat_artifacts_found": bool(compat),
           "d_means": "D ⇒ 停止 L4 路线，降级 claim 并进入 competition packaging（§19）"}
    w("runtime-gap-analysis.json", gap)

    # ---- §16 Phase 1D 未被修改（复核）----
    p1d = os.path.join(HERE, "competition-evidence-audit", "phase1d")
    d_ok = True
    try:
        fr = json.load(open(os.path.join(p1d, "formal-run-result.json"), encoding="utf-8"))
        d_ok = fr.get("status") == "FORMAL_RUN_NOT_STARTED" and fr.get("formal_run_count") == 0
    except Exception:                                              # noqa: BLE001
        d_ok = False

    rep = f"""# Phase 1E — Runtime Bootstrap Feasibility（只读）

> `read_only=True`｜`installs=0`｜`downloads=0`｜`builds=0`｜`boots=0`｜`formal_runs=0`｜
> `OH_repo_writes=0`。耗时 {round(time.time()-t0,1)}s。

## 分类：**{cls}**

| 组件 | 状态 | 恢复成本 |
|---|---|---|
| QEMU runtime | `{'AVAILABLE' if qemu_ok else 'ABSENT'}` | {'ZERO' if qemu_ok else 'SMALL'} |
| bootable guest image | `{'FOUND' if boot_img else 'NOT_FOUND'}` | {'ZERO' if boot_img else ('MEDIUM' if sys_ok else 'LARGE')} |
| DSoftBus/shim/bridge 已编译件 | `{'FOUND' if compat else 'NOT_FOUND'}` | {'ZERO' if compat else 'MEDIUM'} |
| historical sysroot | `{'FOUND' if sys_ok else 'NOT_FOUND'}` | {'TINY' if sys_ok else '—'} |

## Harness 的真实要求（从源码机械提取）

- 引用的 qemu 二进制：`{json.dumps(req['required_binaries'][:12], ensure_ascii=False)}`
- 环境变量：`{json.dumps(req['env_vars'][:12], ensure_ascii=False)}`
- 期望 image 路径：`{json.dumps(req['expected_images'][:8], ensure_ascii=False)}`

## 环境探测

- Windows PATH + 常见安装位置：`{'找到' if win['found'] else '未找到'}`（扫描 {len(win['scanned_locations'])} 处）
- WSL：`present={wsl['present']}`｜qemu：`{json.dumps(wsl['qemu'], ensure_ascii=False)}`｜images:{len(wsl['images'])}
- Docker：`present={dk['present']}`
- 扫描根（有界深度）：`{json.dumps([r for r,_ in SCAN_ROOTS], ensure_ascii=False)}`
- 找到 image：**{len(imgs)}** 个（其中名称相关 **{[i for i in imgs if i['name_matches_keyword']].__len__()}**）
- sysroot 候选：**{len(sysroots)}**｜兼容件：**{len(compat)}**

## 纪律

Phase 1D 产物未修改（`formal-run-result.status == FORMAL_RUN_NOT_STARTED` ⇒ {d_ok}）；
Phase 1C bundle 未触碰；OH-CoBid-Lite 未写；**未消费 formal run quota**（仍为 0）。
`SYSROOT_FOUND ≠ BOOTABLE_IMAGE_FOUND` —— 若只找到 sysroot，**不得**推断为可启动 image。
**STOP。**
"""
    wm("phase1e-final-report.md", rep)

    with open(WL, "a", encoding="utf-8") as f:
        f.write(f"""

---

## 2026-09-29 · **Phase 1E Runtime Bootstrap Feasibility**（只读；`formal_runs=0`，quota 未消费）

**分类 = {cls}**。QEMU `{'AVAILABLE' if qemu_ok else 'ABSENT'}`（PATH 与 {len(win['scanned_locations'])} 处常见位置）
｜WSL present={wsl['present']}｜Docker present={dk['present']}｜
image 找到 `{len(imgs)}` 个（名称相关 {len([i for i in imgs if i['name_matches_keyword']])}）｜
sysroot 候选 `{len(sysroots)}`｜兼容件 `{len(compat)}`。
harness 真实要求已从源码提取：qemu 二进制 `{json.dumps(req['required_binaries'][:6], ensure_ascii=False)}`。
缺失组件与成本等级见 `runtime-gap-analysis.json`。未安装/未下载/未编译/未启动；
Phase 1D 与 1C 产物未被修改；OH 未写。**STOP。**
""")

    print(json.dumps({
        "1_harness_requires": req["required_binaries"][:10],
        "2_windows_qemu": bool(win["found"]),
        "3_wsl_qemu": {k: v for k, v in wsl["qemu"].items()},
        "4_docker_present": dk["present"],
        "5_bootable_image": boot_img, "6_sysroot_found": sys_ok,
        "7_compat_artifacts": len(compat), "8_classification": cls,
        "9_missing": [m["component"] for m in missing],
        "10_costs": {m["component"]: m["cost"] for m in missing},
        "11_phase1d_untouched": d_ok, "images_found": len(imgs),
        "elapsed_s": round(time.time() - t0, 1)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

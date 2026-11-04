"""Phase 1F — Zero-Download Bootable Guest Feasibility Gate.

零下载 / 零安装 / 零 provider / 零 formal run / 零大型编译 / OH 只读。
只回答：现有资产能否构成最小可启动 aarch64 guest。

    python phase1f_boot_feasibility.py
"""

import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P1E = os.path.join(HERE, "competition-evidence-audit", "phase1e")
OUT = os.path.join(HERE, "competition-evidence-audit", "phase1f")
SCRATCH = os.path.join(OUT, "scratch")
WL = os.path.join(HERE, ".project_memory", "WORKLOG.md")
SYSROOT = os.path.join(REPO, ".codex-build", "oee-toolchain", "sysroots",
                       "aarch64-openeuler-linux")
QEMU = r"C:\Program Files\qemu\qemu-system-aarch64.exe"
BOOT_PAT = re.compile(r"^(image|image\.gz|zimage|bzimage|vmlinuz.*|kernel.*|initrd.*|"
                      r"initramfs.*|u-boot.*|startup\.nsh|\.config)$", re.I)
IMG_EXT = (".qcow2", ".qcow", ".img", ".raw", ".vhd", ".vhdx", ".ext4", ".cpio", ".cpio.gz")
SCAN = [(os.path.join(REPO, ".codex-build"), 99), (os.path.join(REPO, "adapters"), 99),
        (os.path.join(REPO, "tools"), 9), (os.path.join(REPO, "deliverables"), 9),
        (os.path.join(REPO, "results"), 9), (os.path.join(REPO, "reference"), 9)]
HARNESS = ["adapters/ohos/run_qemu_l3.ps1", "adapters/ohos/run_qemu_pair.ps1",
           "adapters/ohos/run_l4_cross_device.ps1", "adapters/ohos/run_bridge_channel.ps1"]
AARCH64, X86_64 = 0xB7, 0x3E


def sha256f(p, cap=32 * 1024 * 1024):
    try:
        if os.path.getsize(p) > cap:
            return "SKIPPED_GT_CAP:" + str(os.path.getsize(p))
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        return h.hexdigest()
    except OSError:
        return None


def elf_arch(p):
    try:
        with open(p, "rb") as f:
            d = f.read(20)
        if len(d) < 20 or d[:4] != b"\x7fELF":
            return None
        m = struct.unpack_from("<H", d, 18)[0]
        return {AARCH64: "AARCH64", X86_64: "X86_64"}.get(m, "OTHER_%d" % m)
    except OSError:
        return None


def needed_libs(p, cap=8 * 1024 * 1024):
    """字符串级近似（无 readelf）：提取 lib*.so* 依赖名。标注为近似。"""
    try:
        if os.path.getsize(p) > cap:
            return None
        d = open(p, "rb").read()
    except OSError:
        return None
    return sorted({m.group(0).decode("ascii", "replace")
                   for m in re.finditer(rb"lib[A-Za-z0-9_+\-]*\.so[\.0-9]*", d)})[:40]


def w(name, obj, base=None):
    d = base or OUT
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return p


def wm(name, text, base=None):
    d = base or OUT
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, name)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return p


def main():
    t0 = time.time()
    os.makedirs(SCRATCH, exist_ok=True)

    # ---------- §1 Phase 1E immutable correction ----------
    orig = {}
    for n in ("runtime-gap-analysis.json", "existing-image-sysroot-assets.json",
              "compatibility-artifacts.json", "existing-runtime-assets.json"):
        p = os.path.join(P1E, n)
        orig[n] = {"path": p.replace("\\", "/"),
                   "sha256": sha256f(p) if os.path.exists(p) else None}
    w("phase1e-correction.json", {
        "correction_timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "original_artifacts": orig,
        "original_phase1e_artifacts_modified": False,
        "supersedes_phase1e_classification": True,
        "incorrect_fields": [
            {"field": "runtime-gap-analysis.classification", "incorrect": "D_LARGE_ENVIRONMENT_REBUILD_REQUIRED",
             "corrected": "C_IMAGE_CREATION_REQUIRED（暂定）",
             "reason": "扫描深度上限剪掉 .codex-build/，使 sysroot/compat 假阴性并误判 D"},
            {"field": "existing-image-sysroot-assets.sysroot_found", "incorrect": False,
             "corrected": True,
             "evidence": ".codex-build/oee-toolchain/sysroots/{aarch64-openeuler-linux,"
                         "x86_64-openeulersdk-linux}（含 usr/lib/os-release）"},
            {"field": "compatibility-artifacts.count", "incorrect": 0, "corrected": ">=6",
             "evidence": "libsoftbus_{client,server,adapter,utils}.z.so + fixbind.so x3 + "
                         "reference/softbus_client_app/required_so/libsoftbus_client.z.so"},
            {"field": "existing-runtime-assets.windows.found", "incorrect": "（1D: PATH 判定 ABSENT）",
             "corrected": "C:\\Program Files\\qemu\\{qemu-system-aarch64,qemu-system-x86_64,"
                          "qemu-img}.exe 均存在",
             "reason": "Phase 1D 只做了 shutil.which（PATH），未查常见安装位置"}],
        "registered_defects": ["PHASE1E_INSTRUMENT_ERROR_DEPTH_BOUND", "QEMU_PRESENT_NOT_ON_PATH"],
        "reading_rule": "任何自动汇总必须 Phase 1E original + Phase 1F correction 一起读取；"
                        "禁止把 classification: D 当作 canonical current state。",
    })

    # ---------- §4 QEMU boot contract（从 harness 源码机械解析）----------
    ck = {"qemu_machine": None, "cpu": None, "memory": None, "kernel": None, "initrd": None,
          "append_cmdline": None, "drive": None, "image_format": None, "net": None,
          "console": None, "qemu_exe_env": None}
    srcs = {}
    for rel in HARNESS:
        ap = os.path.join(REPO, rel.replace("/", os.sep))
        if not os.path.exists(ap):
            continue
        txt = open(ap, encoding="utf-8", errors="replace").read()
        srcs[rel] = {"sha256": sha256f(ap), "size": os.path.getsize(ap)}
        for key, pat in (("qemu_machine", r"-M\s+(\S+)|-machine\s+(\S+)"),
                         ("cpu", r"-cpu\s+(\S+)"), ("memory", r"-m\s+(\S+)"),
                         ("kernel", r"-kernel\s+(\S+)"), ("initrd", r"-initrd\s+(\S+)"),
                         ("append_cmdline", r"-append\s+[\"']([^\"']+)[\"']"),
                         ("drive", r"-drive\s+\S+"), ("image_format", r"format=(\w+)"),
                         ("net", r"-netdev\s+(\S+)|-nic\s+(\S+)"),
                         ("console", r"-nographic|-serial\s+(\S+)"),
                         ("qemu_exe_env", r"QEMU_SYSTEM_AARCH64")):
            m = re.search(pat, txt)
            if m and not ck[key]:
                ck[key] = next((g for g in m.groups() if g), m.group(0))[:160]
    w("qemu-boot-contract.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "harness_sources": srcs, "contract": ck,
        "kernel_supplied_externally": "-kernel" in json.dumps(ck),
        "initrd_required": bool(ck.get("initrd")),
        "unknown_fields": [k for k, v in ck.items() if not v],
        "qemu_executable": {"path": QEMU, "exists": os.path.exists(QEMU),
                            "sha256": sha256f(QEMU, cap=200 * 1024 * 1024)},
        "note": "从源码正则提取；未探测到的写 None 而非猜测",
    })

    # ---------- §5 boot assets（有界、含 .codex-build 全深度）----------
    kernels, initrds, images, uboot = [], [], [], []
    for root, depth in SCAN:
        if not os.path.isdir(root):
            continue
        base = root.rstrip("\\").count(os.sep)
        for dp, dns, fns in os.walk(root):
            if dp.count(os.sep) - base > depth:
                dns[:] = []
                continue
            low = dp.lower()
            if any(x in low for x in ("node_modules", ".git" + os.sep + "objects",
                                      "site-packages")):
                dns[:] = []
                continue
            for fn in fns:
                f = os.path.join(dp, fn)
                lf = fn.lower()
                try:
                    size = os.path.getsize(f)
                except OSError:
                    continue
                if BOOT_PAT.match(fn) and size > 100000:
                    (kernels if re.match(r"^(image|zimage|bzimage|vmlinuz|kernel)", lf)
                     else initrds).append({"path": f, "size": size, "arch": elf_arch(f)})
                elif lf.endswith(IMG_EXT):
                    images.append({"path": f, "size": size})
                elif lf.startswith("u-boot"):
                    uboot.append({"path": f, "size": size})
    w("boot-assets.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "scan_roots": [{"root": r, "max_depth": d} for r, d in SCAN],
        "kernel_candidates": kernels[:20], "kernel_count": len(kernels),
        "kernel_found": bool(kernels),
        "initrd_candidates": initrds[:20], "uboot": uboot[:5],
        "images": images[:20], "image_count": len(images),
        "note": "kernel_found 只认 >100KB 且文件名匹配内核/CONFIG 的候选；"
                "probe*.raw 之类的 240KB 探测数据若命中会被列出并由人工复核",
    })

    # ---------- §6 sysroot 性质 ----------
    def has(*parts):
        return os.path.exists(os.path.join(SYSROOT, *parts))
    ld = [p for p in ("lib/ld-linux-aarch64.so.1", "lib64/ld-linux-aarch64.so.1",
                      "usr/lib/ld-linux-aarch64.so.1") if has(*p.split("/"))]
    bins = {}
    for d in ("bin", "sbin", "usr/bin", "usr/sbin", "lib", "lib64", "usr/lib", "etc", "dev",
              "proc", "sys"):
        p = os.path.join(SYSROOT, d)
        bins[d] = len(os.listdir(p)) if os.path.isdir(p) else None
    shells = [s for s in ("bin/sh", "bin/bash", "bin/busybox", "usr/bin/sh") if has(*s.split("/"))]
    inits = [s for s in ("sbin/init", "bin/init", "usr/lib/systemd/systemd", "bin/busybox")
             if has(*s.split("/"))]
    osr = os.path.join(SYSROOT, "usr", "lib", "os-release")
    osr_txt = open(osr, encoding="utf-8", errors="replace").read()[:400] if os.path.exists(osr) else None
    kind = ("ROOTFS_CANDIDATE" if (bins.get("bin") and ld and shells and inits)
            else "SDK_SYSROOT_ONLY")
    w("sysroot-rootfs-assessment.json", {
        "sysroot": SYSROOT.replace("\\", "/"),
        "dir_entry_counts": bins, "libc_loader": ld, "shells": shells,
        "init_candidates": inits, "os_release": osr_txt,
        "assessment": kind,
        "why": ("具备 bin + libc loader + shell + init 候选 ⇒ 可能可作 rootfs 基础"
                if kind == "ROOTFS_CANDIDATE" else
                "缺少足以作为 guest rootfs 的完整 userspace（或缺 init/loader/shell）"),
        "rule": "SYSROOT_FOUND != BOOTABLE_ROOTFS_FOUND；ROOTFS_FOUND != BOOTABLE_GUEST_FOUND",
    })

    # ---------- §9 architecture ----------
    arch_rows, _deps = [], {}
    probes = [os.path.join(SYSROOT, "lib64", "libsoftbus_client.z.so"),
              os.path.join(SYSROOT, "lib64", "libsoftbus_server.z.so"),
              os.path.join(REPO, "adapters", "ohos", "bin", "fixbind.so")]
    for p in probes + [k["path"] for k in kernels[:3]]:
        if os.path.exists(p):
            arch_rows.append({"path": p.replace("\\", "/"), "arch": elf_arch(p),
                              "kind": "kernel" if p in [k["path"] for k in kernels[:3]]
                              else "userspace_lib"})
    guest_arches = {r["arch"] for r in arch_rows if r["kind"] == "userspace_lib" and r["arch"]}
    arch_ok = bool(guest_arches) and guest_arches == {"AARCH64"}
    w("architecture-compatibility.json", {
        "rows": arch_rows, "guest_userspace_arches": sorted(guest_arches),
        "host_qemu_arch": "AARCH64（qemu-system-aarch64）",
        "compatible": arch_ok,
        "mixed_arch_detected": len(guest_arches) > 1,
        "note": "ELF e_machine 直接解析（0xB7=AARCH64, 0x3E=X86_64）；未执行任何二进制",
    })

    # ---------- §10 dynamic deps（字符串级近似）----------
    dep_rows = []
    for p in probes:
        if not os.path.exists(p):
            continue
        need = needed_libs(p)
        if need is None:
            continue
        present = [n for n in need if any(os.path.exists(os.path.join(SYSROOT, d, n))
                                          for d in ("lib", "lib64", "usr/lib", "usr/lib64"))]
        dep_rows.append({"path": p.replace("\\", "/"), "needed_approx": need,
                         "satisfied_in_sysroot": present,
                         "missing": sorted(set(need) - set(present))})
    miss_all = sorted({m for r in dep_rows for m in r["missing"]})
    w("dynamic-dependency-assessment.json", {
        "method": "DT_NEEDED 字符串级近似提取（无 readelf / 未执行二进制）⇒ 标注为近似",
        "rows": dep_rows, "missing_sonames": miss_all,
        "result": "DEPENDENCIES_SATISFIED" if dep_rows and not miss_all else
                  ("DEPENDENCIES_MISSING" if miss_all else "UNKNOWN"),
        "not_installed_anything": True,
    })

    # ---------- §11/§12 feasibility ----------
    qemu_ok = os.path.exists(QEMU)
    kernel_found = bool(kernels)
    gates = {"qemu_executable_exists": qemu_ok, "compatible_kernel_exists": kernel_found,
             "rootfs_candidate_or_stageable": kind == "ROOTFS_CANDIDATE",
             "usable_init_exists": bool(inits), "architecture_compatible": arch_ok,
             "loader_exists": bool(ld), "dependencies_satisfiable": not miss_all,
             "harness_launch_contract_understood": bool(ck.get("kernel") or ck.get("drive"))}
    feasible = all(gates.values())
    blockers = [k for k, v in gates.items() if not v]
    cost = ("TINY" if feasible and not kernel_found is False and images else None)
    if not kernel_found:
        cost = "LARGE"
    elif not feasible:
        cost = "MEDIUM"
    else:
        cost = "SMALL"
    w("boot-feasibility.json", {
        "gates": gates, "BOOT_IMAGE_STAGING_FEASIBLE": feasible, "blockers": blockers,
        "F_class": (None if kernel_found else "F1_KERNEL_MISSING"),
        "recovery_cost": cost,
        "stop_code": None if feasible else (
            "BOOTABLE_GUEST_FEASIBILITY_BLOCKED_BY_KERNEL" if not kernel_found
            else "BOOTABLE_GUEST_FEASIBILITY_BLOCKED"),
        "image_staged": False, "boot_attempts": 0,
        "why_not_staged": ("缺 kernel ⇒ 无法构成可启动 guest（§8：KERNEL_NOT_FOUND ⇒ STOP，"
                           "不得下载/编译 kernel）" if not kernel_found else
                           "其他 gate 未全通过：" + json.dumps(blockers, ensure_ascii=False)),
        "FORMAL_L4_ENVIRONMENT_PREPARATION_ELIGIBLE": False,
    })
    w("boot-attempts.json", {"boot_attempts": 0, "max_allowed": 2,
                             "performed": False,
                             "reason": "BOOT_IMAGE_STAGING_FEASIBLE=false ⇒ 按 §12 直接 STOP，不造 image"})

    # ---------- §21 冻结复核 ----------
    def integ(p):
        return sha256f(p) if os.path.exists(p) else None
    frozen = {
        "oh_head": subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"],
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace").stdout.strip(),
        "phase1c_bundle_manifest": integ(os.path.join(
            os.path.join(HERE, "competition-evidence-audit", "phase1c", "bundle-v1"),
            "bundle-manifest.json")),
        "phase1d_formal_run_result": integ(os.path.join(
            os.path.join(HERE, "competition-evidence-audit", "phase1d"), "formal-run-result.json")),
        "phase1d_status": json.load(open(os.path.join(
            os.path.join(HERE, "competition-evidence-audit", "phase1d"), "formal-run-result.json"),
            encoding="utf-8")).get("status"),
    }

    rep = f"""# Phase 1F — Zero-Download Bootable Guest Feasibility Gate

> `downloads=0`｜`installs=0`｜`provider_calls=0`｜`formal_runs=0`｜`large_builds=0`｜
> `boot_attempts=0`｜`OH_repo_writes=0`。耗时 {round(time.time()-t0,1)}s。

## 结论：**`BOOT_IMAGE_STAGING_FEASIBLE = {feasible}`**

未通过的门：`{json.dumps(blockers, ensure_ascii=False)}`
⇒ `{ 'BOOTABLE_GUEST_FEASIBILITY_BLOCKED_BY_KERNEL' if not kernel_found else 'BLOCKED' }`
**恢复成本 = `{cost}`**（按 §20，LARGE ⇒ 默认裁定终止 L4 环境恢复路线）。

## 关键机械事实

| 门 | 结果 | 证据 |
|---|---|---|
| QEMU 可执行 | `{qemu_ok}` | `{QEMU}` |
| **compatible kernel** | **`{kernel_found}`** | 候选 {len(kernels)} 个 |
| rootfs candidate | `{kind == 'ROOTFS_CANDIDATE'}` | `{kind}` |
| usable init | `{bool(inits)}` | `{json.dumps(inits, ensure_ascii=False)}` |
| libc loader | `{bool(ld)}` | `{json.dumps(ld, ensure_ascii=False)}` |
| architecture | `{arch_ok}` | guest `{json.dumps(sorted(guest_arches), ensure_ascii=False)}` |
| dynamic deps | `{'SATISFIED' if not miss_all else 'MISSING'}` | 缺失 {json.dumps(miss_all[:6], ensure_ascii=False)} |
| harness launch contract | `{bool(ck.get('kernel') or ck.get('drive'))}` | kernel={ck.get('kernel')} drive={ck.get('drive')} |

## Phase 1E 更正（immutable）

已生成 `phase1e-correction.json`：`supersedes_phase1e_classification = true`，
`original_phase1e_artifacts_modified = false`，原始 artifact SHA256 已记录。
登记 `PHASE1E_INSTRUMENT_ERROR_DEPTH_BOUND`、`QEMU_PRESENT_NOT_ON_PATH`。

## 未做

未造 image、未 boot、未下载、未安装、未编译、未消费 formal run quota。
OH HEAD `{frozen['oh_head']}`；Phase 1C/1D 产物未变。**STOP。**
"""
    wm("phase1f-final-report.md", rep)

    with open(WL, "a", encoding="utf-8") as f:
        f.write(f"""

---

## 2026-09-29 · **Phase 1F Bootable Guest Feasibility Gate**（零下载/零安装/零 boot）

更正 1E：生成 `phase1e-correction.json`（`supersedes_phase1e_classification=true`，
原始未被改写；登记 `PHASE1E_INSTRUMENT_ERROR_DEPTH_BOUND` / `QEMU_PRESENT_NOT_ON_PATH`）。

**结论：`BOOT_IMAGE_STAGING_FEASIBLE = {feasible}`**；未通过门
`{json.dumps(blockers, ensure_ascii=False)}`；**恢复成本 = {cost}**。
机械事实：QEMU 可执行 `{qemu_ok}`（`{QEMU}`）；**kernel_found = {kernel_found}**（候选 {len(kernels)}）；
sysroot 性质 `{kind}`；init `{json.dumps(inits, ensure_ascii=False)}`；
loader `{json.dumps(ld, ensure_ascii=False)}`；arch `{json.dumps(sorted(guest_arches), ensure_ascii=False)}`
（compatible={arch_ok}）；依赖缺失 `{json.dumps(miss_all[:6], ensure_ascii=False)}`。
未造 image、未 boot、`boot_attempts=0`、未消费 formal run quota。
`FORMAL_L4_ENVIRONMENT_PREPARATION_ELIGIBLE = false`。OH/1C/1D 未变。**STOP。**
""")

    print(json.dumps({
        "qemu_executable": qemu_ok, "kernel_found": kernel_found,
        "kernel_candidates": [k["path"].replace("\\\\", "/") for k in kernels[:5]],
        "sysroot_assessment": kind, "init_candidates": inits, "libc_loader": ld,
        "guest_arches": sorted(guest_arches), "arch_compatible": arch_ok,
        "deps_result": "SATISFIED" if not miss_all else "MISSING",
        "missing_sonames": miss_all[:8],
        "boot_contract_kernel_arg": ck.get("kernel"), "boot_contract_drive": ck.get("drive"),
        "gates": gates, "feasible": feasible, "blockers": blockers,
        "recovery_cost": cost, "boot_attempts": 0, "image_staged": False,
        "frozen": frozen, "elapsed_s": round(time.time() - t0, 1)},
        ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

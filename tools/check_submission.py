#!/usr/bin/env python3
"""Check whether the competition submission package is complete and safe."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
from pathlib import Path
from typing import Any


REQUIRED_FILES = (
    "README.md",
    "deliverables/README.md",
    "deliverables/作品简介.md",
    "deliverables/项目文档.md",
    "deliverables/视频脚本.md",
    "docs/architecture.md",
    "docs/execution_status.md",
    "docs/protocol.md",
    "docs/experiment_spec.md",
    "results/README.md",
    "adapters/ohos/README.md",
    "adapters/ohos/evidence/README.md",
)


def _check_file(root: Path, relative: str, required: bool = True) -> dict[str, Any]:
    path = root / relative
    return {
        "name": relative,
        "ok": path.is_file(),
        "required": required,
        "detail": "present" if path.is_file() else "missing",
    }


def _check_media(root: Path) -> dict[str, Any]:
    suffixes = {".pptx", ".ppt", ".mp4", ".mov", ".pdf"}
    found = sorted(
        (
            path
            for path in (root / "deliverables").rglob("*")
            if path.is_file()
            and path.suffix.lower() in suffixes
            and "答辩草稿" not in path.name
        ),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    current_path = found[0] if found else None
    current = str(current_path.relative_to(root)) if current_path else ""
    superseded = len(found) - 1 if found else 0
    detail = current or "no final PPT, video, or PDF; material creation deferred"
    if superseded:
        detail += f"; {superseded} older draft(s) present"
    video_detail = _verify_video(current_path) if current_path and current_path.suffix.lower() in {".mp4", ".mov"} else None
    ok = bool(found) and (video_detail is None or bool(video_detail["ok"]))
    if video_detail is not None:
        detail += "; " + video_detail["detail"]
    return {
        "name": "deliverables/video-or-slides",
        "ok": ok,
        "required": True,
        "detail": detail,
        "current": current,
        "superseded_count": superseded,
    }


def _verify_video(path: Path) -> dict[str, Any]:
    """Check that the submitted video has metadata and can decode completely."""
    try:
        probe = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries",
                "format=duration:stream=codec_type,width,height", "-of", "json", str(path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        payload = json.loads(probe.stdout) if probe.returncode == 0 else {}
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        return {"ok": False, "detail": "cannot inspect video: " + str(exc)}
    video = next((stream for stream in payload.get("streams", []) if stream.get("codec_type") == "video"), None)
    duration = float((payload.get("format") or {}).get("duration") or 0)
    width = int((video or {}).get("width") or 0)
    height = int((video or {}).get("height") or 0)
    if video is None or duration <= 0 or width <= 0 or height <= 0:
        return {"ok": False, "detail": "video metadata is incomplete"}
    decoded = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", os.devnull],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if decoded.returncode != 0:
        return {"ok": False, "detail": "video decode failed: " + decoded.stderr[-300:].strip()}
    return {"ok": True, "detail": f"video {width}x{height}, {duration:.1f}s, full decode passed"}


def _check_figures(root: Path) -> dict[str, Any]:
    figures = sorted((root / "deliverables" / "figures").glob("*.svg"))
    return {
        "name": "deliverables/figures",
        "ok": len(figures) >= 4,
        "required": True,
        "detail": f"{len(figures)} SVG figure(s)",
    }


def _git_tracked_files(root: Path) -> list[str] | None:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=root,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        return None
    return [item for item in result.stdout.decode("utf-8", errors="replace").split("\0") if item]


def _check_tracked_secrets(root: Path) -> dict[str, Any]:
    tracked = _git_tracked_files(root)
    if tracked is None:
        return {
            "name": "tracked-secrets",
            "ok": False,
            "required": False,
            "detail": "not a Git worktree; skipped",
        }

    names = {Path(path).name.lower() for path in tracked}
    risky = sorted(
        name
        for name in names
        if name == ".env"
        or name.startswith("credentials.")
        or name.endswith(".pem")
        or name.endswith(".key")
    )
    return {
        "name": "tracked-secrets",
        "ok": not risky,
        "required": True,
        "detail": ", ".join(risky) if risky else "no obvious secret files tracked",
    }


def _check_l3_claim(root: Path) -> dict[str, Any]:
    checklist = root / "adapters" / "ohos" / "verification-checklist.md"
    if not checklist.is_file():
        return {
            "name": "L3-claim-discipline",
            "ok": False,
            "required": True,
            "detail": "verification checklist missing",
        }

    report_path = (
        root
        / "adapters"
        / "ohos"
        / "evidence"
        / "qemu-runs"
        / "run-20260916-092052"
        / "l3-report.json"
    )
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        report = {}
    text = checklist.read_text(encoding="utf-8", errors="replace")
    l3_row = next(
        (line for line in text.splitlines() if "L3 双机验证" in line and line.lstrip().startswith("|")),
        "",
    )
    verified = (
        report.get("ok") is True
        and (report.get("device_trust") or {}).get("ok") is True
        and (report.get("directed_chain") or {}).get("ok") is True
        and (report.get("discovery") or {}).get("ok") is True
        and "已通过" in l3_row
    )
    return {
        "name": "L3-claim-discipline",
        "ok": verified,
        "required": True,
        "detail": (
            "L3 report verifies trust, directed chain, and discovery; scope remains QEMU compatibility stack"
            if verified
            else "L3 status is missing or overclaimed"
        ),
    }


def _load_evidence_checker(root: Path):
    spec = importlib.util.spec_from_file_location(
        "_ohcobid_evidence_citations",
        root / "tools" / "check_evidence_citations.py",
    )
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _check_evidence_citations(root: Path) -> dict[str, Any]:
    """Every claim must be backed by a registered, present, committed artifact."""
    module = _load_evidence_checker(root)
    if module is None:
        return {
            "name": "evidence-citations",
            "ok": False,
            "required": True,
            "detail": "tools/check_evidence_citations.py not loadable",
        }
    report = module.evaluate(root)
    problems = report.get("problems", [])
    return {
        "name": "evidence-citations",
        "ok": bool(report.get("ok")),
        "required": True,
        "detail": problems[0] if problems else report.get("detail", ""),
        "problem_count": len(problems),
    }


def build_report(root: Path) -> dict[str, Any]:
    checks = [_check_file(root, relative) for relative in REQUIRED_FILES]
    checks.append(_check_media(root))
    checks.append(_check_figures(root))
    checks.append(_check_tracked_secrets(root))
    checks.append(_check_l3_claim(root))
    checks.append(_check_evidence_citations(root))
    ready = all(check["ok"] for check in checks if check["required"])
    return {
        "submission_ready": ready,
        "checks": checks,
    }


def _print_human(report: dict[str, Any]) -> None:
    for check in report["checks"]:
        marker = "OK" if check["ok"] else "PENDING"
        required = "required" if check["required"] else "optional"
        print(f"[{marker:7}] {check['name']} ({required}): {check['detail']}")
    print(f"submission_ready={report['submission_ready']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Repository root.",
    )
    parser.add_argument("--json", action="store_true", help="Print JSON.")
    parser.add_argument("--out", type=Path, help="Write JSON report.")
    args = parser.parse_args()

    report = build_report(args.root.resolve())
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print_human(report)
    return 0 if report["submission_ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

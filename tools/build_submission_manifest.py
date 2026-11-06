#!/usr/bin/env python3
"""Build a hash manifest for the current competition submission artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REQUIRED = (
    "README.md",
    "deliverables/README.md",
    "deliverables/作品简介.md",
    "deliverables/OH-CoBid-Lite-演示视频.mp4",
    "deliverables/项目文档.md",
    "docs/architecture/ARCHITECTURE.md",
    "docs/EXECUTION-STATUS.md",
    "docs/results/EXPERIMENT-SPEC.md",
    "docs/PROTOCOL.md",
    "results/README.md",
    "adapters/ohos/README.md",
    "adapters/ohos/evidence/README.md",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def latest_deck(root: Path) -> Path:
    candidates = sorted(
        (
            path
            for path in (root / "deliverables").glob("OH-CoBid-Lite-*.pptx")
            if not re.search(r"-v\d+\.pptx$", path.name)
        ),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        raise FileNotFoundError(
            "No final PPTX found. Presentation work is deferred until the project is complete."
        )
    return candidates[0]


def git_revision(root: Path) -> dict[str, Any]:
    def run(*args: str) -> str:
        result = subprocess.run(
            ["git", *args],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        return result.stdout.strip() if result.returncode == 0 else ""

    return {
        "commit": run("rev-parse", "HEAD"),
        "branch": run("branch", "--show-current"),
        "dirty": bool(run("status", "--porcelain")),
    }


def build_manifest(root: Path) -> dict[str, Any]:
    deck = latest_deck(root)
    paths = [root / relative for relative in REQUIRED]
    paths.append(deck)
    missing = [str(path.relative_to(root)) for path in paths if not path.is_file()]
    artifacts = [
        {
            "path": str(path.relative_to(root)).replace("\\", "/"),
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
        }
        for path in paths
        if path.is_file()
    ]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "git": git_revision(root),
        "current_deck": str(deck.relative_to(root)).replace("\\", "/"),
        "claim_level": "L1 bridge validation",
        "missing": missing,
        "artifacts": artifacts,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(".codex-build/submission-manifest.json"),
    )
    args = parser.parse_args()
    root = args.root.resolve()
    out = args.out if args.out.is_absolute() else root / args.out
    manifest = build_manifest(root)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 1 if manifest["missing"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

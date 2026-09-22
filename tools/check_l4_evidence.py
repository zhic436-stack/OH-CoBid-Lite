#!/usr/bin/env python3
"""Validate the evidence produced by one L4 DSoftBus compatibility-stack run."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


def _load(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot load {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def evaluate(result_path: Path, relay_path: Path, config_path: Path, node_logs: list[Path]) -> dict[str, Any]:
    problems: list[str] = []
    result = _load(result_path)
    relay = _load(relay_path)
    config_sha = hashlib.sha256(config_path.read_bytes()).hexdigest()

    if result.get("runs") != 18:
        problems.append("result runs must equal 18")
    if (result.get("network") or {}).get("transport") != "dsoftbus":
        problems.append("result network.transport must equal dsoftbus")
    if result.get("criteria_passed") is not True:
        problems.append("registered criteria did not pass")
    reproducibility = result.get("reproducibility") or {}
    if reproducibility.get("transport_config_sha256") != config_sha:
        problems.append("result does not bind the supplied transport config hash")
    summary = relay.get("summary") or {}
    for key, minimum in {
        "agent_connects": 3,
        "device_connects": 2,
        "cross_device_sent": 1,
        "cross_device_received": 1,
    }.items():
        if int(summary.get(key, 0)) < minimum:
            problems.append(f"relay {key} < {minimum}")
    if int(summary.get("send_rejected", 0)) != 0:
        problems.append("relay recorded rejected sends")
    if int(summary.get("invalid_frames", 0)) != 0:
        problems.append("relay recorded invalid frames")
    events = relay.get("events") or []
    if any("payload" in event for event in events if isinstance(event, dict)):
        problems.append("relay evidence must not retain message payloads")
    for node_log in node_logs:
        text = node_log.read_text(encoding="utf-8", errors="replace") if node_log.is_file() else ""
        if "BRIDGE_SEND message_id=" not in text:
            problems.append(f"{node_log.name} lacks BRIDGE_SEND")
        if "CALLBACK_BODY result=ok" not in text:
            problems.append(f"{node_log.name} lacks CALLBACK_BODY result=ok")
        if "TTY_FORWARD_ATTEMPT" not in text:
            problems.append(f"{node_log.name} lacks TTY_FORWARD_ATTEMPT")
    return {
        "ok": not problems,
        "result": str(result_path),
        "relay": str(relay_path),
        "config_sha256": config_sha,
        "problems": problems,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result", required=True, type=Path)
    parser.add_argument("--relay", required=True, type=Path)
    parser.add_argument("--transport-config", required=True, type=Path)
    parser.add_argument("--node-log", action="append", required=True, type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = evaluate(args.result, args.relay, args.transport_config, args.node_log)
    except ValueError as exc:
        report = {"ok": False, "problems": [str(exc)]}
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for problem in report["problems"]:
            print("[FAIL] " + problem)
        print("l4_evidence_ok=" + str(report["ok"]))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

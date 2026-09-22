"""L4 跨设备最小 G3：判据预登记 + 结果落盘。

判据在这个模块里**写死**，跑之前就存在，跑完不许改。结果文件会把判据原文
与逐条裁决一起写回去——任何人可以核对「当初说好什么」与「实际拿到多少」。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

REPO_ROOT = Path(__file__).resolve().parents[3]
RESULTS_DIR = REPO_ROOT / "results"
HARNESS_MODULE = "ohcobid.experiments"
DEFAULT_NAME = "l4_cross_device_run"

SUMMARY_KEYS: Sequence[str] = (
    "runs",
    "task_success_rate",
    "error_rate",
    "undetected_error_rate",
    "mean_messages_sent",
    "mean_bytes_sent",
    "mean_llm_calls",
    "mean_total_tokens",
    "mean_duration_ms",
    "mean_broadcast_drops",
    "objection_rate",
)

# ↓↓↓ 预登记判据：跑之前就写在这里，跑完不改 ↓↓↓
REGISTERED_CRITERIA: Mapping[str, Any] = {
    "declared": "跑之前登记，跑完不改",
    "task_count": 3,
    "seed_count": 1,
    "expected_runs": 18,
    "expected_methods": [
        "G0_single",
        "G1_independent",
        "G2_debate",
        "G3_ohcobid_full",
        "G3_ohcobid_no_cross_check",
        "G3_ohcobid_no_calibration",
    ],
    "require_transport_echo": True,
    "require_summary_keys": list(SUMMARY_KEYS),
    "ablation_direction": "G3_ohcobid_full 的 task_success_rate 不低于 G3_ohcobid_no_calibration",
}


def evaluate_criteria(report: Mapping[str, Any], transport: str) -> list[dict[str, Any]]:
    """按预登记判据逐条裁决。返回 [{"criterion", "ok", "detail"}]。"""
    summary: Mapping[str, Any] = report.get("summary") or {}
    methods = list(report.get("methods") or [])
    results: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str) -> None:
        results.append({"criterion": name, "ok": bool(ok), "detail": detail})

    add(
        "task_count == 3",
        report.get("task_count") == REGISTERED_CRITERIA["task_count"],
        "task_count=" + str(report.get("task_count")),
    )
    add(
        "seeds == [0]",
        list(report.get("seeds") or []) == [0],
        "seeds=" + json.dumps(report.get("seeds")),
    )
    add(
        "runs == 18",
        report.get("runs") == REGISTERED_CRITERIA["expected_runs"],
        "runs=" + str(report.get("runs")),
    )
    add(
        "methods 与登记一致",
        methods == list(REGISTERED_CRITERIA["expected_methods"]),
        "methods=" + ",".join(methods),
    )
    echo = (report.get("network") or {}).get("transport")
    add(
        "结果文件回写 transport",
        echo == transport,
        "network.transport=" + str(echo) + " 期望=" + str(transport),
    )
    incomplete = [
        m for m in methods if not set(SUMMARY_KEYS).issubset(set((summary.get(m) or {}).keys()))
    ]
    add(
        "每个方法都有完整 summary 字段",
        not incomplete,
        "缺字段的方法=" + (",".join(incomplete) if incomplete else "无"),
    )
    full = (summary.get("G3_ohcobid_full") or {}).get("task_success_rate")
    abla = (summary.get("G3_ohcobid_no_calibration") or {}).get("task_success_rate")
    add(
        "消融方向：full >= no_calibration",
        full is not None and abla is not None and full >= abla,
        "full=" + str(full) + " no_calibration=" + str(abla),
    )
    return results


def _run_snapshot(transport_config: str | None) -> dict[str, Any]:
    """Record only reproducibility identifiers, never secrets or task content."""
    def git(*args: str) -> str:
        proc = subprocess.run(
            ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, encoding="utf-8"
        )
        return proc.stdout.strip() if proc.returncode == 0 else "unavailable"

    snapshot = {"git_head": git("rev-parse", "HEAD"), "git_dirty": git("status", "--porcelain") != ""}
    if transport_config:
        config_path = Path(transport_config)
        snapshot["transport_config"] = str(config_path)
        snapshot["transport_config_sha256"] = hashlib.sha256(config_path.read_bytes()).hexdigest()
    return snapshot


def enrich_report(
    report: Mapping[str, Any], transport: str, transport_config: str | None = None
) -> dict[str, Any]:
    """把判据原文与逐条裁决写回结果文件。"""
    enriched: dict[str, Any] = dict(report)
    enriched["transport_run"] = {
        "requested": transport,
        "scope": (
            "OpenHarmony 兼容栈（openEuler Embedded + DSoftBus）经 QEMU 桥；"
            "Python Agent 决策仍在宿主机，不是 OpenHarmony 真机侧 Agent 执行"
            if transport == "dsoftbus"
            else "同进程 loopback 离线实验，不含设备通信"
        ),
    }
    enriched["reproducibility"] = _run_snapshot(transport_config)
    enriched["criteria"] = dict(REGISTERED_CRITERIA)
    verdicts = evaluate_criteria(enriched, transport)
    enriched["criteria_results"] = verdicts
    enriched["criteria_passed"] = all(item["ok"] for item in verdicts)
    return enriched


def run_cross_device(
    *,
    transport: str = "loopback",
    name: str = DEFAULT_NAME,
    limit: int = 3,
    seeds: str = "0",
    output_dir: str | None = None,
    trace_dir: str | None = None,
    env_file: str | None = None,
    transport_config: str | None = None,
    extra_args: Sequence[str] = (),
) -> dict[str, Any]:
    """调用既有实验框架跑一遍，然后把判据裁决写回结果文件。"""
    out = Path(output_dir) if output_dir else RESULTS_DIR
    path = out / (name + ".json")
    if path.exists():
        raise FileExistsError("拒绝覆盖既有实验结果：" + str(path) + "；请使用新的 --name")
    cmd = [
        sys.executable,
        "-m",
        HARNESS_MODULE,
        "--name",
        name,
        "--limit",
        str(limit),
        "--seeds",
        seeds,
        "--transport",
        transport,
        "--output-dir",
        str(out),
    ]
    if trace_dir:
        cmd += ["--trace-dir", str(trace_dir)]
    if env_file:
        cmd += ["--env-file", str(env_file)]
    if transport_config:
        cmd += ["--transport-config", str(transport_config)]
    cmd += list(extra_args)

    env = dict(os.environ)
    env["PYTHONPATH"] = "src" + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run(
        cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, encoding="utf-8"
    )
    if proc.returncode != 0:
        raise RuntimeError(
            "实验框架退出码 "
            + str(proc.returncode)
            + " | STDOUT: "
            + (proc.stdout or "")[-2000:]
            + " | STDERR: "
            + (proc.stderr or "")[-2000:]
        )
    if not path.is_file():
        raise RuntimeError("实验框架没有产出 " + str(path))
    payload = json.loads(path.read_text(encoding="utf-8"))
    enriched = enrich_report(payload, transport, transport_config)
    path.write_text(json.dumps(enriched, ensure_ascii=False, indent=2), encoding="utf-8")
    return enriched


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="L4 跨设备最小 G3（3 任务 x 1 seed）")
    parser.add_argument("--transport", default="loopback", choices=["loopback", "dsoftbus"])
    parser.add_argument("--name", default=DEFAULT_NAME)
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--seeds", default="0")
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--trace-dir", default=None)
    parser.add_argument("--env-file", default=None)
    parser.add_argument("--transport-config", default=None, help="每 Agent DSoftBus 网关配置 JSON")
    parser.add_argument("--real", action="store_true", help="使用真实模型；凭据仅从 --env-file 读取")
    parser.add_argument("--model", default=None, help="真实模型名覆盖")
    parser.add_argument("--agent-models", default=None, help="每 Agent 模型映射，原样传给实验入口")
    parser.add_argument("--warmup-epochs", type=int, default=None, help="校准热身轮数")
    args = parser.parse_args(argv)

    report = run_cross_device(
        transport=args.transport,
        name=args.name,
        limit=args.limit,
        seeds=args.seeds,
        output_dir=args.output_dir,
        trace_dir=args.trace_dir,
        env_file=args.env_file,
        transport_config=args.transport_config,
        extra_args=(
            (["--real"] if args.real else [])
            + (["--model", args.model] if args.model else [])
            + (["--agent-models", args.agent_models] if args.agent_models else [])
            + (["--warmup-epochs", str(args.warmup_epochs)] if args.warmup_epochs is not None else [])
        ),
    )
    print("实验 " + str(report.get("name")) + "：" + str(report.get("runs")) + " 次运行")
    for item in report["criteria_results"]:
        flag = "PASS" if item["ok"] else "FAIL"
        print("[" + flag + "] " + item["criterion"] + " —— " + item["detail"])
    print("criteria_passed=" + str(report["criteria_passed"]))
    return 0 if report["criteria_passed"] else 1

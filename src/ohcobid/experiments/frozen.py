"""W3 冻结闸门：把「实验设计」变成可执行、可校验的约束。

方案（三十一、W3）要求冻结 12 项：Prompt / Model / Temperature / Bid 规则 /
Calibration / alpha-beta-gamma / Cross-check 规则 / Task Dataset / Sample Size /
Seed / Budget / Statistical Test。

本模块把它落成一份 JSON 配置 + 一个校验器，分两类：

* ``enforce``  —— 机器可校验（数据集哈希、任务数、seeds、Debate 轮数、方法集、模型名）；
* ``declared`` —— 当前 CLI 层拿不到的量（temperature、Bid 规则、Cross-check 规则、
  探索策略…）。它们**只声明、不假装被校验**，校验报告里会显式列成 unverifiable。

任何一项不一致都**拒绝启动** —— 这是方案 W3 「禁止根据测试结果修改实验设计」的
可执行版本，也是本项目「判据跑前预登记、跑完不改」纪律的延伸。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

CONFIG_SCHEMA_VERSION = 1
REQUIRED_TOP = ("schema_version", "name", "dataset", "sample", "methods", "declared")


class FrozenConfigError(RuntimeError):
    """冻结配置本身不可用（文件缺失、JSON 非法、缺字段、版本不符）。"""


class FrozenViolation(RuntimeError):
    """运行参数与冻结配置不一致。按 W3 纪律，此时必须拒绝启动。"""


#: 文本指纹的规范化模式：CRLF -> LF。
#: 冻结指纹保护的是「**内容**没变」，不是「某个操作系统里的**字节表现**没变」——
#: 同一份数据在 Windows 检出是 CRLF、在 Linux/macOS 检出是 LF，内容完全一致。
HASH_MODE_TEXT_LF = "text_lf_normalized"


def sha256_file(path: str | Path) -> str:
    """**原始字节**哈希。对换行敏感，只用于确实需要字节一致性的场合。"""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sha256_text_file(path: str | Path) -> str:
    """**文本内容**哈希：先把 CRLF 归一为 LF 再哈希。

    同一份内容无论在 Windows（CRLF）还是 Linux/macOS（LF）检出，指纹都一致。
    与 ``tests/test_vdr_isolation.py`` 的 ``sha256_normalized`` 采用同一套规范化。
    """
    data = Path(path).read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def load_frozen(path: str | Path) -> dict[str, Any]:
    """读入冻结配置；同时把配置文件自身的 sha256 挂到 _config_sha256。"""
    target = Path(path)
    if not target.is_file():
        raise FrozenConfigError("冻结配置不存在：" + str(target))
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise FrozenConfigError("冻结配置不是合法 JSON：" + str(exc)) from exc
    if not isinstance(payload, dict):
        raise FrozenConfigError("冻结配置顶层必须是 JSON 对象")
    missing = [key for key in REQUIRED_TOP if key not in payload]
    if missing:
        raise FrozenConfigError("冻结配置缺少字段：" + ", ".join(missing))
    version = payload.get("schema_version")
    if version != CONFIG_SCHEMA_VERSION:
        raise FrozenConfigError(
            "冻结配置 schema_version=" + str(version) + "，本模块只认 " + str(CONFIG_SCHEMA_VERSION)
        )
    payload["_config_sha256"] = sha256_text_file(target)
    payload["_config_path"] = str(target)
    return payload


def _check(report: dict[str, Any], name: str, expected: Any, actual: Any) -> None:
    ok = expected == actual
    report["verified"].append(
        {"field": name, "ok": ok, "expected": expected, "actual": actual}
    )
    if not ok:
        report["problems"].append(
            name + " 不一致：配置=" + json.dumps(expected, ensure_ascii=False) + " 实际=" + json.dumps(actual, ensure_ascii=False)
        )


def verify_frozen(
    frozen: Mapping[str, Any],
    *,
    dataset_path: str | Path,
    tasks: Sequence[Any],
    seeds: Sequence[int],
    debate_rounds: int,
    methods: Sequence[str],
    model: str | None = None,
) -> dict[str, Any]:
    """校验当前运行参数是否与冻结配置一致；不一致抛 FrozenViolation。

    返回校验报告（含 verified / declared_only / problems），便于原样落盘留痕。
    """
    report: dict[str, Any] = {
        "frozen_name": frozen.get("name"),
        "config_sha256": frozen.get("_config_sha256"),
        "verified": [],
        "declared_only": [],
        "problems": [],
    }

    dataset = frozen.get("dataset") or {}
    sample = frozen.get("sample") or {}

    _check(report, "dataset.sha256", dataset.get("sha256"), sha256_text_file(dataset_path))
    if dataset.get("hash_mode") is not None:
        _check(report, "dataset.hash_mode", dataset.get("hash_mode"), HASH_MODE_TEXT_LF)
    _check(report, "dataset.task_count", dataset.get("task_count"), len(tasks))
    _check(report, "sample.seeds", list(sample.get("seeds") or []), list(seeds))
    _check(report, "sample.debate_rounds", sample.get("debate_rounds", frozen.get("debate_rounds")), debate_rounds)
    _check(report, "methods", list(frozen.get("methods") or []), list(methods))
    expected_runs = sample.get("runs_expected")
    if expected_runs is not None:
        _check(
            report,
            "sample.runs_expected",
            expected_runs,
            len(tasks) * len(seeds) * len(methods),
        )
    frozen_model = ((frozen.get("model") or {}).get("name"))
    if model is not None and frozen_model is not None:
        _check(report, "model.name", frozen_model, model)

    declared = frozen.get("declared") or {}
    for key in sorted(declared):
        report["declared_only"].append(
            {
                "field": key,
                "value": declared[key],
                "verifiable": False,
                "reason": "CLI 层拿不到该量，仅声明冻结",
            }
        )

    report["ok"] = not report["problems"]
    if report["problems"]:
        raise FrozenViolation(
            "运行参数与冻结配置 " + str(frozen.get("name")) + " 不一致，拒绝启动："
            + " | ".join(report["problems"])
        )
    return report

"""W3 冻结闸门的离线测试：不触网、不依赖 QEMU。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ohcobid.experiments.frozen import (
    FrozenConfigError,
    FrozenViolation,
    load_frozen,
    sha256_file,
    verify_frozen,
)

REPO = Path(__file__).resolve().parents[1]
DATASET = REPO / "datasets" / "tasks_v1.json"
CONFIG = REPO / "src" / "ohcobid" / "experiments" / "configs" / "frozen_v1.json"

METHODS = [
    "G0_single",
    "G1_independent",
    "G2_debate",
    "G3_ohcobid_full",
    "G3_ohcobid_no_cross_check",
    "G3_ohcobid_no_calibration",
]


def _args(**overrides):
    base = {
        "dataset_path": DATASET,
        "tasks": [0] * 30,
        "seeds": [0, 1, 2, 3, 4],
        "debate_rounds": 1,
        "methods": list(METHODS),
        "model": "deepseek-chat",
    }
    base.update(overrides)
    return base


def _frozen():
    return load_frozen(CONFIG)


def test_shipped_config_loads_and_hashes_the_real_dataset():
    frozen = _frozen()
    assert frozen["name"] == "ohcobid-frozen-v1"
    assert frozen["_config_sha256"]
    assert frozen["dataset"]["sha256"] == sha256_file(DATASET)


def test_shipped_config_passes_on_matching_run_parameters():
    report = verify_frozen(_frozen(), **_args())
    assert report["ok"] is True
    assert report["problems"] == []
    fields = {item["field"] for item in report["verified"]}
    assert "dataset.sha256" in fields
    assert "dataset.task_count" in fields
    assert "sample.seeds" in fields
    assert "methods" in fields
    assert "sample.runs_expected" in fields


def test_declared_fields_are_marked_unverifiable():
    report = verify_frozen(_frozen(), **_args())
    assert report["declared_only"]
    for item in report["declared_only"]:
        assert item["verifiable"] is False
        assert item["reason"]


def test_dataset_content_change_is_rejected(tmp_path):
    other = tmp_path / "tasks.json"
    other.write_text(json.dumps({"seed": 1, "count": 0, "categories": [], "tasks": []}), encoding="utf-8")
    with pytest.raises(FrozenViolation) as excinfo:
        verify_frozen(_frozen(), **_args(dataset_path=other))
    assert "dataset.sha256" in str(excinfo.value)


def test_task_count_change_is_rejected():
    with pytest.raises(FrozenViolation):
        verify_frozen(_frozen(), **_args(tasks=[0] * 29))


def test_extra_tasks_are_rejected():
    with pytest.raises(FrozenViolation):
        verify_frozen(_frozen(), **_args(tasks=[0] * 31))


def test_seed_change_is_rejected():
    with pytest.raises(FrozenViolation):
        verify_frozen(_frozen(), **_args(seeds=[0, 1, 2]))


def test_debate_round_change_is_rejected():
    with pytest.raises(FrozenViolation):
        verify_frozen(_frozen(), **_args(debate_rounds=3))


def test_model_change_is_rejected():
    with pytest.raises(FrozenViolation):
        verify_frozen(_frozen(), **_args(model="deepseek-reasoner"))


def test_method_change_is_rejected():
    with pytest.raises(FrozenViolation):
        verify_frozen(_frozen(), **_args(methods=list(METHODS[:4])))


def test_missing_config_file_raises_config_error(tmp_path):
    with pytest.raises(FrozenConfigError):
        load_frozen(tmp_path / "nope.json")


def test_config_missing_required_field_raises_config_error(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"schema_version": 1, "name": "x"}), encoding="utf-8")
    with pytest.raises(FrozenConfigError) as excinfo:
        load_frozen(bad)
    assert "dataset" in str(excinfo.value)


def test_schema_version_is_enforced(tmp_path):
    payload = json.loads(CONFIG.read_text(encoding="utf-8"))
    payload["schema_version"] = 99
    bad = tmp_path / "v99.json"
    bad.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(FrozenConfigError):
        load_frozen(bad)

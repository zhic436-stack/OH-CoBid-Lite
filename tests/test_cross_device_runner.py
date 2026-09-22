"""跨设备 runner 的离线测试：不触网、不需要 QEMU、不依赖设备侧。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ohcobid.experiments.cross_device import (
    REGISTERED_CRITERIA,
    SUMMARY_KEYS,
    enrich_report,
    evaluate_criteria,
)
from ohcobid.experiments.transports import (
    TransportConfigError,
    TransportModeUnavailable,
    load_transport_config,
    make_transports,
)

REPO = Path(__file__).resolve().parents[1]
L4_MIN = REPO / "results" / "l4_min_g3.json"


class _FakeAgent:
    def __init__(self, agent_id: str) -> None:
        self.agent_id = agent_id


def _load(echo: str | None = "loopback") -> dict:
    """读上一轮的离线结果当样本；network.transport 是新字段，旧文件没有。"""
    report = json.loads(L4_MIN.read_text(encoding="utf-8"))
    if echo is not None:
        report.setdefault("network", {})["transport"] = echo
    return report


def test_criteria_are_declared_before_running() -> None:
    assert REGISTERED_CRITERIA["expected_runs"] == 18
    assert len(REGISTERED_CRITERIA["expected_methods"]) == 6
    assert "declared" in REGISTERED_CRITERIA


def test_enrich_echoes_criteria_and_passes_on_a_conforming_report() -> None:
    enriched = enrich_report(_load(), "loopback")
    assert enriched["criteria"] == dict(REGISTERED_CRITERIA)
    assert enriched["criteria_results"]
    assert enriched["criteria_passed"] is True
    assert enriched["transport_run"]["requested"] == "loopback"


def test_schema_is_isomorphic_to_l4_min_g3() -> None:
    report = _load()
    enriched = enrich_report(report, "loopback")
    assert set(report.keys()).issubset(set(enriched.keys()))
    for method in report["methods"]:
        assert set(SUMMARY_KEYS).issubset(set(enriched["summary"][method].keys()))


def test_transport_mismatch_is_caught() -> None:
    enriched = enrich_report(_load(echo="loopback"), "dsoftbus")
    assert enriched["criteria_passed"] is False
    failed = [item["criterion"] for item in enriched["criteria_results"] if not item["ok"]]
    assert any("transport" in name for name in failed)


def test_missing_summary_field_is_caught() -> None:
    report = _load()
    report["summary"]["G3_ohcobid_full"].pop("objection_rate")
    verdicts = evaluate_criteria(report, "loopback")
    hit = [item for item in verdicts if item["criterion"].startswith("每个方法")]
    assert hit and hit[0]["ok"] is False and "G3_ohcobid_full" in hit[0]["detail"]


def test_loopback_transports_are_keyed_by_agent_id() -> None:
    agents = [_FakeAgent("agent_A"), _FakeAgent("agent_B")]
    transports = make_transports(agents, seed=0)
    assert sorted(transports.keys()) == ["agent_A", "agent_B"]
    for transport in transports.values():
        transport.stop()


def test_unknown_transport_mode_is_rejected() -> None:
    with pytest.raises(ValueError):
        make_transports([], seed=0, mode="carrier-pigeon")


def test_dsoftbus_without_device_config_raises_instead_of_silently_falling_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """没有设备配置时必须显式报错——悄悄退回环回会把同进程结果伪装成跨设备结果。"""
    monkeypatch.setattr(
        "ohcobid.transport.dsoftbus.build_gateway_from_env",
        lambda **kwargs: None,
    )
    with pytest.raises(TransportModeUnavailable):
        make_transports([_FakeAgent("agent_A")], seed=0, mode="dsoftbus")


def test_transport_config_requires_every_agent_and_valid_ports() -> None:
    agents = [_FakeAgent("agent_A"), _FakeAgent("agent_B")]
    with pytest.raises(TransportConfigError, match="Agent"):
        load_transport_config(
            {"schema_version": 1, "agents": {"agent_A": {"host": "127.0.0.1", "port": 19527}}},
            agents,
        )
    with pytest.raises(TransportConfigError, match="port"):
        load_transport_config(
            {
                "schema_version": 1,
                "agents": {
                    "agent_A": {"host": "127.0.0.1", "port": 0},
                    "agent_B": {"host": "127.0.0.1", "port": 19528},
                },
            },
            agents,
        )

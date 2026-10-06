"""Phase4B protocol plumbing（垂直切片）：显式选择 + 未知 fail closed + @1 字节不变。"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planner_dispatch as pd
import worker_runtime as wr


def test_worker_default_is_v1_frozen_bytes():
    assert wr.worker_protocol_version() == wr.WORKER_PROTOCOL_V1
    assert wr.sys_worker() == wr.SYS_WORKER_V1
    assert wr.SYS_WORKER is wr.SYS_WORKER_V1


def test_worker_v2_explicit_selection():
    assert wr.worker_protocol_version(wr.WORKER_PROTOCOL_V2) == wr.WORKER_PROTOCOL_V2
    s = wr.sys_worker(wr.WORKER_PROTOCOL_V2)
    assert s is wr.SYS_WORKER_V2 and s.startswith(wr.SYS_WORKER_V1)
    assert "steps_remaining" in s and "探索不是 deliverable" in s


def test_worker_unknown_protocol_fails_closed():
    with pytest.raises(wr.UnknownWorkerProtocol):
        wr.worker_protocol_version("worker-protocol@99")


def test_worker_env_selection_and_unknown_env_fails_closed(monkeypatch):
    monkeypatch.setenv("DSH_WORKER_PROTOCOL", wr.WORKER_PROTOCOL_V2)
    assert wr.worker_protocol_version() == wr.WORKER_PROTOCOL_V2
    monkeypatch.setenv("DSH_WORKER_PROTOCOL", "bogus")
    with pytest.raises(wr.UnknownWorkerProtocol):
        wr.worker_protocol_version()


def test_planner_default_is_v1_and_v2_extends_it():
    assert pd.planner_protocol_version() == pd.PLANNER_PROTOCOL_V1
    assert pd.sys_decompose() == pd.SYS_DECOMPOSE
    v2 = pd.sys_decompose(pd.PLANNER_PROTOCOL_V2)
    assert v2.startswith(pd.SYS_DECOMPOSE) and "deliverable-oriented" in v2

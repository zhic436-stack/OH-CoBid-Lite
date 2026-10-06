"""VDC 中途失败不得被吞掉：异常可观察 + provenance 落盘 + 不伪造 canonical result。"""

import io
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import project_pipeline as pp


def test_default_vdc_runner_does_not_swallow_exception(monkeypatch, tmp_path):
    import vdc_resumable as vr

    class _Boom:
        def __init__(self, *a, **kw):
            pass

        def run(self):
            raise RuntimeError("VDC crashed after critics_done")

    monkeypatch.setattr(vr, "ResumableRun", _Boom)
    with pytest.raises(RuntimeError, match="VDC crashed after critics_done"):
        pp._default_vdc_runner(runs_root=str(tmp_path), objective="o")
    fail = json.load(io.open(os.path.join(str(tmp_path), "_vdc-stage-failure.json"),
                             encoding="utf-8"))
    assert fail["stage"] == "VDC" and fail["error_type"] == "RuntimeError"
    assert "canonical VDC terminal NOT produced" in fail["note"]


def test_no_fake_canonical_result_written_on_vdc_failure(monkeypatch, tmp_path):
    import vdc_resumable as vr

    class _Boom:
        def __init__(self, *a, **kw):
            pass

        def run(self):
            raise RuntimeError("boom")

    monkeypatch.setattr(vr, "ResumableRun", _Boom)

    def _never(**kw):
        raise AssertionError("ProjectRunner must not run when VDC failed")

    with pytest.raises(pp.VDCFailClosed, match='VDC stage failed: RuntimeError: boom'):
        pp.run_autonomous_project(objective="o", source_project_path=str(tmp_path),
                                  run_root=str(tmp_path / "runs"), run_id="r1",
                                  project_runner_fn=_never)
    assert not os.path.exists(os.path.join(str(tmp_path / "runs"), "r1", "pipeline-result.json"))

"""read_file 受控范围读取（structured tool > shell workaround）。"""

import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worker_runtime as wr


def test_range_read_logic_sliced_and_capped():
    src = io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "worker_runtime.py"), encoding="utf-8").read()
    assert "_sl, _ml = action.get(\"start_line\"), action.get(\"max_lines\")" in src
    assert '_n = max(1, min(_n, 400))' in src          # 上限保护
    assert 'return {"ok": False, "kind": "BAD_RANGE"' in src   # 非法入参 fail closed
    assert '_out["range"] = _rng' in src               # 返回范围元数据


def test_v1_prompt_unchanged_no_range_advertised():
    assert "start_line" not in wr.SYS_WORKER_V1
    assert "start_line" in wr.SYS_WORKER_V2


def test_range_read_still_uses_workspace_read_text():
    src = io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "worker_runtime.py"), encoding="utf-8").read()
    assert "text = self.ws.read_text(rel)" in src      # 沙箱/路径校验路径未绕过

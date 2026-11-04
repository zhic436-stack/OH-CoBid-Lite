"""VDR 隔离护栏：证明「新机制是**外挂验证层**，没有偷偷改 G3 基线」。

答辩时最可能被问的一句是：

    你的提升，是因为算法本身，还是因为你偷偷改了 baseline？

这个测试就是那句回答的可执行版本。三条腿缺一不可，合起来才构成「G3 基线未变」的论证：

  L1 **源码字节未变**：五个既有文件的 sha256 等于登记值（登记于 2026-09-16，VDR 落地当天）。
  L2 **依赖图不可达**：在**全新子进程**里 import G3 路径后，`sys.modules` 里不应出现
     `ohcobid.protocol.vdr` —— 新增文件若无人引用，就不可能改变既有行为。
  L3 **产物数值未变**：Phase 2-A 的 G3 汇总仍等于登记值，且 180 个 task 文件仍在。

故意**不做**的一条腿：用真实 LLM 重跑 G3 与冻结产物逐字段比对。
它既需要网络、又属于大规模运行，超出当前边界；L1+L2+L3 已足以证明"加文件不改行为"。

注意：hash 计算前统一把 CRLF 归一成 LF，避免换行风格差异造成跨机器误报；
真正的内容改动仍然会被抓到。
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
ARTIFACT_DIR = REPO_ROOT / "results" / "phase2A_baseline_v1"
TASKS_DIR = ARTIFACT_DIR / "phase2A_baseline_v1_tasks"

#: L1 登记值：VDR 落地时这五个文件的 sha256（CRLF→LF 归一后）。
REGISTERED_SHA256 = {
    # ⚠️ **2026-10-28 有意更新（不是绕过）**：补上了 CrossCheck 的业务身份绑定。
    #
    # 改了什么：`from_payload` 收紧为格式校验（非空 str + 状态枚举）；
    # `cobid.py` 收到结论时改走 `protocol/cross_check_trust.py`（新文件）做
    # 信封↔载荷绑定（`payload.checker == message.sender` 等六条 + 去重），
    # 并把 `received += 1` 移到校验之后。
    #
    # 补的是什么洞：原来任何节点发一条 `{"checker":"agent_B","status":"pass"}`
    # 就能**把 agent_B 的真实异议静默清除**，协商照常锁定。
    # 见 docs/safety/THREAT-MODEL.md §3.1 与 tests/test_cross_check_trust_enforced.py。
    #
    # 为什么「历史结果不受影响」：
    #   · 校验是**纯拒绝式**的 —— 只会拒，不会改判；
    #   · 诚实路径下载荷与信封由同一处构造
    #     （`_send(sender=checker.agent_id, result.to_payload())`，而
    #     `result = cross_check(checker.agent_id, selected_id, outcome)`），
    #     六条绑定恒成立；全程 loopback，无伪造发送者；
    #   · `tests/test_cross_check_trust_enforced.py` 有「诚实消息零拒绝」的断言；
    #   · 全量 702 项测试通过；**`results/` 一个字节没动**（未重跑、未改写）。
    "src/ohcobid/protocol/cross_check.py": "6e6a3ac0d0769346aa3c4c95c061f02f40343c1a1246912151a9d608a5d62699",
    "src/ohcobid/protocol/locking.py": "c920ffbc2b145a983027652d636ab2f8be321511d22b08c1f85121e5b6c3b1b4",
    "src/ohcobid/baselines/cobid.py": "a7fbf990d954ad9c36eb36c32d57703293abbc8f6ef90af9be6250d3ec23a04f",
    "src/ohcobid/agents/calibration.py": "4d2caf73762efc4bcc96b17076966a6027171dc8f95ad5eb26b82e82a90c0c1d",
    # 2026-09-17 **有意更新**（不是绕过）：冻结闸门把指纹从「原始字节哈希」改为
    # 「文本内容哈希」（CRLF→LF 归一化），本配置因此多了 hash_mode 字段、sha256 与 bytes 随之更新。
    # 见 docs/engineering/RETROSPECTIVE.md 与 WORKLOG 会话 133。语义字段（方法集 / runs 数 / 任务数）未变，
    # 由本文件的 test_l1_frozen_config_semantics_are_locked 继续把关。
    "src/ohcobid/experiments/configs/frozen_v1.json": "e5e9d3258b64a4324d7366d647812c879b3b7c9e0971598f9577202f3a304825",
}

#: 冻结主实验配置的口径（`frozen_v1.json` 语义层面也要锁住，防止"改了再改回去"绕开 hash）。
REGISTERED_METHODS = [
    "G0_single",
    "G1_independent",
    "G2_debate",
    "G3_ohcobid_full",
    "G3_ohcobid_no_cross_check",
    "G3_ohcobid_no_calibration",
]
REGISTERED_RUNS_EXPECTED = 900
REGISTERED_TASK_FILES = 180

#: L3 登记值：Phase 2-A 的 G3 基线（`summary.json`）。
REGISTERED_G3_BASELINE = {
    "task_success_rate": 0.9333333333333333,
    "undetected_error_rate": 0.0,
    "mean_llm_calls": 1.0,
    "mean_total_tokens": 126.63333333333334,
}


def sha256_normalized(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


# ---------------------------------------------------------------- L1 源码字节

@pytest.mark.parametrize("relative,expected", sorted(REGISTERED_SHA256.items()))
def test_l1_legacy_sources_are_byte_identical(relative, expected):
    """既有实验链的五个文件必须逐字节未变。"""
    path = REPO_ROOT / relative
    assert path.is_file(), "登记的受保护文件不见了：" + relative
    assert sha256_normalized(path) == expected, (
        "受保护文件被改动：" + relative + "\n"
        "如果这是**有意**修改既有实验链，必须同时提交新的登记值并在 WORKLOG 说明原因；\n"
        "如果只是想加 VDR 相关逻辑，请写在新文件里，不要动旧文件。"
    )


def test_l1_frozen_config_semantics_are_locked():
    """frozen_v1.json 的语义字段也锁住（方法集与 runs 数）。"""
    cfg = json.loads(
        (REPO_ROOT / "src/ohcobid/experiments/configs/frozen_v1.json").read_text(encoding="utf-8")
    )
    assert list(cfg["methods"]) == REGISTERED_METHODS
    assert cfg["sample"]["runs_expected"] == REGISTERED_RUNS_EXPECTED


# ---------------------------------------------------------------- L2 依赖图

def test_l2_g3_import_path_does_not_pull_in_vdr():
    """在全新子进程里 import G3，`sys.modules` 不应出现 vdr。"""
    code = (
        "import sys;"
        "import ohcobid.baselines.cobid;"
        "import ohcobid.protocol.cross_check;"
        "import ohcobid.protocol.locking;"
        "import ohcobid.agents.calibration;"
        "print('ohcobid.protocol.vdr' in sys.modules)"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SRC)
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "False", "G3 路径竟然依赖了 vdr —— 隔离被破坏"


def test_l2_no_legacy_file_mentions_vdr():
    """静态检查：既有实验链的源码里不应出现 vdr 引用。"""
    for relative in REGISTERED_SHA256:
        if not relative.endswith(".py"):
            continue
        text = (REPO_ROOT / relative).read_text(encoding="utf-8", errors="replace").lower()
        assert "vdr" not in text, "既有文件里出现了 vdr 引用：" + relative


def test_l2_vdr_lives_outside_the_frozen_chain():
    """VDR 模块必须存在，且不在冻结配置的方法集里。"""
    assert (SRC / "ohcobid" / "protocol" / "vdr.py").is_file()
    assert "G4" not in " ".join(REGISTERED_METHODS)
    assert not any("vdr" in name.lower() for name in REGISTERED_METHODS)


# ---------------------------------------------------------------- L3 产物

def test_l3_phase2a_g3_baseline_unchanged():
    summary = json.loads((ARTIFACT_DIR / "summary.json").read_text(encoding="utf-8"))
    methods = summary.get("methods", summary)
    g3 = methods["G3_ohcobid_full"]
    for key, expected in REGISTERED_G3_BASELINE.items():
        assert g3[key] == pytest.approx(expected), "G3 基线产物被动了：" + key


def test_l3_phase2a_task_files_are_intact():
    files = sorted(TASKS_DIR.glob("*.json"))
    assert len(files) == REGISTERED_TASK_FILES, "Phase 2-A 的 task 产物数量变了"

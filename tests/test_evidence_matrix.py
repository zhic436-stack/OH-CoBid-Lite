"""**证据总表里的每一个路径都必须真实存在**。

## 为什么值得单独一条

`docs/review/COMPETITION-EVIDENCE-MATRIX.md` 是给评委当索引用的一张表 ——
**它指错一个路径，整张表的可信度就归零**。

2026-10-31 建表时实际写错过一次：写了 `src/ohcobid/protocol/bidding.py`，
而 Python 侧的竞价实际在 `src/ohcobid/agents/agent.py::propose_bid`（**根本没有 bidding.py**）。

**⇒ 这类错只能机器查。** 人眼看不出来，因为它「看起来该在那儿」。

## 查什么

从总表里抽出所有**反引号内、像仓库路径**的字符串（含 `/` 且带扩展名），
逐个 `Path.exists()`。缺一个就红。

## 不查什么

- 不查语义（路径存在 ≠ 表里那句话对）；
- 不查裸文件名（表里为了简洁用 `vdr.py` 这种简称，无法唯一定位）。
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "docs" / "review" / "COMPETITION-EVIDENCE-MATRIX.md"

#: 反引号里、含 `/`、带这些扩展名 —— 才当成「仓库路径」
PATH_RE = re.compile(r"`([A-Za-z0-9_./\-]+\.(?:py|md|ets|c|h|json|jpeg|png|docx|xlsx))`")


def _paths() -> set[str]:
    text = MATRIX.read_text(encoding="utf-8")
    out: set[str] = set()
    for raw in PATH_RE.findall(text):
        # 只认**带目录**的引用（裸文件名表里当简称用，无法唯一定位）
        if "/" in raw:
            out.add(raw)
    return out


def test_matrix_file_exists() -> None:
    assert MATRIX.is_file(), "证据总表不见了"


def test_every_path_in_matrix_exists() -> None:
    """总表里写的每个路径都得真的在。"""
    missing = sorted(p for p in _paths() if not (ROOT / p).exists())
    assert not missing, (
        "证据总表里引用了不存在的路径：\n  " + "\n  ".join(missing)
        + "\n\n⇒ 改路径，或把那条证据标成「未做」。"
        "\n   **别让它看起来像存在。**"
    )


def test_matrix_covers_all_seven_dimensions() -> None:
    """外部评审给的七个维度，一个都不能少。"""
    text = MATRIX.read_text(encoding="utf-8")
    dims = ("赛道定位", "技术创新", "系统实现", "可靠性", "性能", "可复现性", "展示效果")
    missing = [d for d in dims if d not in text]
    assert not missing, f"缺维度：{missing}"


def _truth() -> dict[str, str]:
    """现算三个数字，**不写死**。

    2026-11-05 修：原来这里写死 `("868", ...)` 和 `("46", ...)`。
    加了测试与闸门之后，总表更新成了 889 / 54，**这条测试还在要 868 / 46** ——
    于是它变红，而红的原因不是总表错了，是断言自己停在旧值。

    **把「正确答案」写死，检查就会和被检查对象一起过期。**
    """
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "tools"))
    import check_number_consistency as n
    import presubmit

    return {
        "272": "宿主测试",
        str(n.truth_pytest()): "pytest 测试项",
        str(len(presubmit.CHECKS) + 1): "自动化闸门",
    }


def test_matrix_states_the_three_numbers_with_units() -> None:
    """三个数字必须**带口径**出现 —— 防止被加成一个夸大的总数。"""
    text = MATRIX.read_text(encoding="utf-8")
    for needle, why in _truth().items():
        assert needle in text, f"总表没写 {needle}（{why}）"
    # **必须有「不能相加」这句话**
    assert "不能相加" in text or "不可相加" in text, (
        "总表必须明写这三个数字不能相加 —— 否则会被读成一个夸大的测试总数"
    )


def test_matrix_keeps_the_freeze_boundary() -> None:
    """冻结基线与「允许打破的三种情况」必须在表里。"""
    text = MATRIX.read_text(encoding="utf-8")
    assert "a53debe" in text, "没写冻结基线 commit"
    for needle in ("正确性缺陷", "参赛硬性要求", "演示阻断"):
        assert needle in text, f"允许打破冻结的条件缺「{needle}」"


def test_matrix_does_not_claim_dsoftbus_is_working() -> None:
    """DSoftBus 必须写成「兼容评估环境已打通、OpenHarmony 硬件未验证」。

    ⚠️ **2026-10-31 修正了这条断言本身。**

    原来它要求「必须明写未打通」，并禁止出现「已打通」——
    但 `adapters/ohos/evidence/qemu-runs/run-20260916-092052/` 里有一份
    **机器可读的成功记录**（`l3-report.json` 全部 `ok: true`：
    hichain 配对成功、会话两端建立、双向收发 payload 完整）。

    **⇒ 那条断言在强制一个假话，而且它挡住了纠正。**
    正确的边界不是「未打通」，是「**打通了，但不在 OpenHarmony 硬件上**」。
    """
    text = MATRIX.read_text(encoding="utf-8")
    # ① 必须写清「兼容环境已打通」这件事
    assert "DSoftBus" in text, "总表没提 DSoftBus"
    assert ("兼容" in text) or ("评估环境" in text), (
        "总表必须写明 DSoftBus 那次的运行环境是**兼容 / 评估环境**，不是官方硬件"
    )
    # ② **不许**把它说成 OpenHarmony 硬件上打通
    for bad in ("OpenHarmony 硬件上打通", "真机上打通", "鸿蒙真机已打通"):
        assert bad not in text, f"总表出现不能声明的说法：{bad}"
    # ③ 也不许反过来继续写「会话未打通」—— 那是低报
    assert "会话未打通" not in text, (
        "总表还在写「DSoftBus 会话未打通」，但 2026-09-16 那次是成功的"
        "（run-20260916-092052/l3-report.json 全部 ok:true）。"
        "⇒ 改成「兼容评估环境已打通、OpenHarmony 硬件未验证」。"
    )

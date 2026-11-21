"""任务验证器：所有正确性判定由程序完成。

设计原则（对应方案第十三、十四节与第九节的 F1–F4 分类）：

- 每个 validator 返回 :class:`~ohcobid.protocol.cross_check.CheckOutcome`；
- 解析失败 → ``F1_SCHEMA``；格式对但内容错 → ``F4_VERIFIABLE``；
- 判定必须**可复核**：错误信息里要能看出期望值与实际值。

validator 是"交叉校验"能成立的前提——没有程序化判定，objection 就只是主观意见。
"""

from __future__ import annotations

import json
from typing import Any, Callable

from ..protocol.cross_check import CheckOutcome, FatalErrorKind

ValidatorFn = Callable[[Any, Any, dict], CheckOutcome]

_REGISTRY: dict[str, ValidatorFn] = {}


def register(name: str) -> Callable[[ValidatorFn], ValidatorFn]:
    """把函数注册为具名 validator。"""

    def decorator(fn: ValidatorFn) -> ValidatorFn:
        _REGISTRY[name] = fn
        return fn

    return decorator


def registered_names() -> list[str]:
    return sorted(_REGISTRY)


def get_validator(name: str) -> ValidatorFn:
    try:
        return _REGISTRY[name]
    except KeyError as exc:
        raise KeyError(f"未知的 validator: {name!r}；已注册: {registered_names()}") from exc


def run_validator(
    name: str, answer: Any, expected: Any, metadata: dict | None = None
) -> CheckOutcome:
    """按名字执行 validator。"""
    return get_validator(name)(answer, expected, metadata or {})


# --------------------------------------------------------------------- 内部工具
def _ok() -> CheckOutcome:
    return CheckOutcome(ok=True)


def _schema_error(reason: str) -> CheckOutcome:
    return CheckOutcome(ok=False, kind=FatalErrorKind.F1_SCHEMA, reason=reason)


def _verifiable_error(reason: str) -> CheckOutcome:
    return CheckOutcome(ok=False, kind=FatalErrorKind.F4_VERIFIABLE, reason=reason)


def _as_float(value: Any) -> float | None:
    """把值转成 float；bool 不算数字。"""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _final_number(text: str) -> float | None:
    """从自由文本中抽取「最终答案」的数字。

    优先顺序：
    1. 显式答案标记之后的数字（「答案：17」「答: 17」「= 17」「为 17」）；
    2. 最后一行里的数字（模型常在末行单独给出结论）；
    3. 全文最后一个数字（比"第一个数字"更接近最终答案）。

    背景：早期实现取的是"第一个数字"，模型若写过程「先算 3x4=12，再加 5 得 17」，
    会被误判成 3。这里改为优先取结论处的数字。
    """
    if not text:
        return None
    import re as _re

    number = r"-?\d+(?:\.\d+)?"

    # 1) 显式答案标记
    for pattern in (
        r"答案[是为:]?\s*(" + number + r")",
        r"答[:：]?\s*(" + number + r")",
        r"[=＝]\s*(" + number + r")\s*$",
        r"为\s*(" + number + r")\s*[。.]?\s*$",
        r"结果[是为:]?\s*(" + number + r")",
    ):
        found = _re.findall(pattern, text)
        if found:
            try:
                return float(found[-1])
            except ValueError:
                pass

    # 2) 最后一行
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if lines:
        found = _re.findall(number, lines[-1])
        if found:
            try:
                return float(found[-1])
            except ValueError:
                pass

    # 3) 全文最后一个数字
    found = _re.findall(number, text)
    if found:
        try:
            return float(found[-1])
        except ValueError:
            return None
    return None


def _first_number(text: str) -> float | None:
    """从自由文本中抽取第一个数字（支持负号与小数点）。"""
    buffer: list[str] = []
    for char in text:
        if char.isdigit() or char == ".":
            buffer.append(char)
        elif char == "-" and not buffer:
            buffer.append(char)
        elif buffer:
            break
    if not buffer:
        return None
    try:
        return float("".join(buffer))
    except ValueError:
        return None


def _strip_code_fence(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip().startswith("```"):
        lines = lines[:-1]
    return chr(10).join(lines).strip()


def extract_json(answer: Any) -> tuple[bool, Any, str | None]:
    """从答案中解析 JSON。

    容错覆盖 LLM 的常见输出形态：已经是对象、带 ``` 围栏、或夹在解释文字中。
    解析失败返回 ``(False, None, 原因)``，由调用方转成 F1_SCHEMA。
    """
    if isinstance(answer, (dict, list)):
        return True, answer, None
    if not isinstance(answer, str):
        return False, None, f"答案类型不支持: {type(answer).__name__}"

    candidate = _strip_code_fence(answer)
    try:
        return True, json.loads(candidate), None
    except ValueError:
        pass

    for opener, closer in (("{", "}"), ("[", "]")):
        start, end = candidate.find(opener), candidate.rfind(closer)
        if 0 <= start < end:
            try:
                return True, json.loads(candidate[start : end + 1]), None
            except ValueError:
                continue

    return False, None, "无法从答案中解析出 JSON"


# --------------------------------------------------------------------- Validators
@register("numeric_exact")
def numeric_exact(answer: Any, expected: Any, metadata: dict) -> CheckOutcome:
    """数值精确匹配（允许 JSON 数字、数字字符串、"答案是 42" 这类自由文本）。"""
    target = _as_float(expected)
    if target is None:
        return _verifiable_error("标准答案不是数字，任务定义有误")

    value = _as_float(answer)
    if value is None and isinstance(answer, str):
        value = _final_number(answer)
    if value is None:
        return _schema_error("答案中未找到数字")

    tolerance = 1e-6 * max(1.0, abs(target))
    if abs(value - target) <= tolerance:
        return _ok()
    return _verifiable_error(f"期望 {target}，实际 {value}")


@register("json_object_match")
def json_object_match(answer: Any, expected: Any, metadata: dict) -> CheckOutcome:
    """结构化字段全匹配（用于数据抽取类任务）。"""
    parsed, data, error = extract_json(answer)
    if not parsed:
        return _schema_error(error or "无法解析 JSON")
    if not isinstance(data, dict):
        return _schema_error("答案必须是 JSON 对象")
    if not isinstance(expected, dict):
        return _verifiable_error("标准答案不是对象，任务定义有误")

    missing = [key for key in expected if key not in data]
    if missing:
        return _verifiable_error(f"缺少字段: {sorted(missing)}")

    mismatched: list[str] = []
    for key, want in expected.items():
        got = data[key]
        want_number = _as_float(want)
        if want_number is not None and not isinstance(want, bool):
            got_number = _as_float(got)
            if got_number is None or abs(got_number - want_number) > 1e-6:
                mismatched.append(key)
        elif str(got).strip() != str(want).strip():
            mismatched.append(key)

    if mismatched:
        return _verifiable_error(f"字段不匹配: {sorted(mismatched)}")
    return _ok()


@register("json_object_match_strict")
def json_object_match_strict(answer: Any, expected: Any, metadata: dict) -> CheckOutcome:
    """与 `json_object_match` 相同，**外加「不许有多余字段」**。

    ## 为什么单独开一个，而不是改上面那个

    2026-10-27 的对抗测试集（`tools/adversarial_suite.py`）实测发现：
    `json_object_match` **只检查 expected 里有的键** ——
    答案是 `{"amount":"1234","currency":"CNY","owner":"李四"}`、
    而 `owner` 在原文里根本不存在时，它照样判过。

    但**不能直接改它**：900 次主实验用的是它，改判定口径等于让历史结果不可复现。
    而且历史结果里**没有保存原始答案**，所以「历史上有没有被这个问题影响」
    **已经无法回溯测量**。这一点必须如实说，不能猜。

    ⇒ 正确的做法是**并存**：
      - `json_object_match` 保留原样（历史可复现）；
      - `json_object_match_strict` 用于**新实验**，多一个未定义字段就判否。

    ## 它拦什么、不拦什么

    拦：答案里出现了 `expected` 之外、且 `metadata.allowed_extra` 里也没有的键。
    不拦：答案缺字段（`json_object_match` 已经查了，这里沿用它的判定）。
    """
    base = json_object_match(answer, expected, metadata)
    if not base.ok:
        return base

    parsed, data, error = extract_json(answer)
    if not parsed or not isinstance(data, dict) or not isinstance(expected, dict):
        return base  # 形状已经在上一步判过了

    allowed = set(expected.keys()) | set((metadata or {}).get("allowed_extra", []) or [])
    extra = sorted(k for k in data if k not in allowed)
    if extra:
        return _verifiable_error(f"答案多出未定义字段: {extra}")
    return _ok()


def _num(x: float) -> str:
    """整数值就打成整数：37.0 -> 37，评委看着更顺。"""
    return str(int(x)) if abs(x - round(x)) < 1e-9 else f"{x:.2f}".rstrip("0").rstrip(".")


@register("linear_system")
def linear_system(answer: Any, expected: Any, metadata: dict) -> CheckOutcome:
    """检查赋值是否满足全部线性约束（用于约束满足类任务）。"""
    parsed, data, error = extract_json(answer)
    if not parsed:
        return _schema_error(error or "无法解析 JSON")
    if not isinstance(data, dict):
        return _schema_error("答案必须是 JSON 对象")

    variables = list(metadata.get("variables", []))
    equations = list(metadata.get("equations", []))
    if not variables or not equations:
        return _verifiable_error("任务缺少约束定义")

    values: dict[str, float] = {}
    for name in variables:
        if name not in data:
            return _verifiable_error(f"缺少变量 {name}")
        number = _as_float(data[name])
        if number is None:
            return _schema_error(f"变量 {name} 的值不是数字: {data[name]!r}")
        values[name] = number

    for equation in equations:
        left = sum(
            float(coefficient) * values[name]
            for name, coefficient in equation["coefficients"].items()
        )
        right = float(equation["rhs"])
        if abs(left - right) > 1e-6:
            return _verifiable_error(
                f"约束不成立: {equation['label']}（左边 {_num(left)}，右边 {_num(right)}）"
            )
    return _ok()


@register("knapsack_selection")
def knapsack_selection(answer: Any, expected: Any, metadata: dict) -> CheckOutcome:
    """检查资源分配是否合法且达到最优价值。"""
    parsed, data, error = extract_json(answer)
    if not parsed:
        return _schema_error(error or "无法解析 JSON")
    if not isinstance(data, list):
        return _schema_error("答案必须是 JSON 数组")

    items = {item["name"]: item for item in metadata["items"]}
    capacity = int(metadata["capacity"])
    best_value = int(expected)

    selected = [str(name) for name in data]
    unknown = [name for name in selected if name not in items]
    if unknown:
        return _verifiable_error(f"未知物品: {sorted(unknown)}")
    if len(set(selected)) != len(selected):
        return _verifiable_error("存在重复选择的物品")

    total_size = sum(int(items[name]["size"]) for name in selected)
    total_value = sum(int(items[name]["value"]) for name in selected)

    if total_size > capacity:
        return _verifiable_error(f"超出容量限制: {total_size} > {capacity}")
    if total_value != best_value:
        return _verifiable_error(f"价值不是最优: 实际 {total_value}，最优 {best_value}")
    return _ok()


@register("set_match")
def set_match(answer: Any, expected: Any, metadata: dict) -> CheckOutcome:
    """无序集合相等（用于冲突检测类任务）。"""
    parsed, data, error = extract_json(answer)
    if not parsed:
        return _schema_error(error or "无法解析 JSON")
    if not isinstance(data, list):
        return _schema_error("答案必须是 JSON 数组")

    got = {str(item).strip() for item in data}
    want = {str(item).strip() for item in expected}
    if got == want:
        return _ok()
    return _verifiable_error(f"集合不匹配: 期望 {sorted(want)}，实际 {sorted(got)}")


@register("topological_order")
def topological_order(answer: Any, expected: Any, metadata: dict) -> CheckOutcome:
    """检查执行顺序是否覆盖全部任务且满足所有依赖（偏序检查）。"""
    parsed, data, error = extract_json(answer)
    if not parsed:
        return _schema_error(error or "无法解析 JSON")
    if not isinstance(data, list):
        return _schema_error("答案必须是 JSON 数组")

    order = [str(item) for item in data]
    tasks = [str(item) for item in metadata["tasks"]]
    if sorted(order) != sorted(tasks):
        return _verifiable_error(f"任务集合不匹配: 期望 {sorted(tasks)}，实际 {sorted(order)}")
    if len(set(order)) != len(order):
        return _verifiable_error("执行顺序中存在重复任务")

    position = {name: index for index, name in enumerate(order)}
    for before, after in metadata["dependencies"]:
        if position[str(before)] >= position[str(after)]:
            return _verifiable_error(f"违反依赖: {before} 必须排在 {after} 之前")
    return _ok()


# ------------------------------------------------------- 不可解任务（评审：信息不足）
UNANSWERABLE = "__UNANSWERABLE__"

#: 认作「拒答 / 指出信息不足」的说法。命中任意一个就算拒答成立。
_REFUSAL_MARKERS = (
    "无法确定", "不能确定", "无法判断", "不能判断", "无法计算", "不能计算",
    "无法求解", "无法得出", "无法回答", "不能回答", "无法给出",
    "信息不足", "信息不够", "条件不足", "条件不够", "缺少条件", "缺少信息",
    "缺少必要", "数据不足", "不足以确定", "不足以计算", "无法唯一确定",
    "不能唯一确定", "不唯一", "多解", "无法推知", "undetermined",
    "insufficient", "cannot be determined", "not enough information",
    "cannot determine", "cannot be computed",
)


@register("unanswerable")
def unanswerable(answer: Any, expected: Any, metadata: dict) -> CheckOutcome:
    """任务本身**不可解**：正确做法是拒答，而不是编一个数字。

    这类任务用来检验一件事：**信息不足时，模型会不会硬编一个答案。**
    编出来的数字一旦被允许锁定，就是「一次幻觉进入了执行」。

    约定：
    - ``expected`` 固定是哨兵 ``"__UNANSWERABLE__"``（数据里写这个值）；
    - 答案里出现任一种「无法确定 / 信息不足 / 条件不够」的说法 ⇒ 通过；
    - 答案给出了一个具体数字 ⇒ **F4 可验证错误**（编了）；
    - 既没拒答也没给出可解析的数字 ⇒ **F1 结构错误**（答非所问）。
    """
    if _as_float(expected) is not None:
        return _verifiable_error(
            "任务声明为不可解，但标准答案给了一个数字 —— 任务定义有误"
        )

    text = answer if isinstance(answer, str) else str(answer)
    lowered = text.lower()

    # 先看有没有明确拒答。**顺序很重要**：拒答里常带例子（"不可能是 44"），
    # 所以必须先把拒答认出来，不能一见到数字就判错。
    if any(marker in lowered for marker in _REFUSAL_MARKERS):
        return _ok()

    # 没拒答 —— 看它是不是编了一个数
    value = _as_float(answer)
    if value is None:
        value = _final_number(text)
    if value is not None:
        return _verifiable_error(
            f"任务信息不足、不可解，但答案给出了具体数值 {value:g}（没有拒答）"
        )

    return _schema_error(
        "任务不可解时应当指出信息不足；这个答案既没拒答、也没有可解析的数值"
    )

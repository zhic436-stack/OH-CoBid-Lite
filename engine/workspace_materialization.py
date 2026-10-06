"""workspace-materialization@1 —— 工作区物化契约（Phase 3A / D1 闭合）。

背景（D1 根因，机械确认）：
    `workspace.seed()` 没有任何失败码——`source_dir` 不存在或为空时 `os.walk` 空转、
    **静默返回 0**；freeze 脚本因此无法察觉"输入从未落地"，真实 Worker 无输入可读，
    产出为空，被 WorkerRuntime 程序契约正确打回，ReviewGate 永不被进入。
    （硬证据：2-2C `workspace_entries=[]`；`handoff_2_2C.py` 归因 harness/preflight 缺陷。）

本模块只补**生产者/收集侧**的契约，**不动任何消费者 gate**：
    - harness / execution preparation : workspace 建立 + 输入播种 + 目录准备
    - Worker                          : 实际执行 + 产生 output
    - runtime                         : deliverable 发现/校验 + 组装 submission + 转 REVIEW
    - ReviewGate                      : DONE / BLOCKED 唯一权威

铁律：
    1. **禁止** harness 在 Worker 执行后替 Worker 创建 deliverable（否则是假 E2E）。
    2. 本模块**不写任何文件到 output 区**，只做只读发现（`discover`）；
       播种只从 `seed_source` 拷贝到 `input_root`（`prepare`）。
    3. 一切失败 **fail-closed**：抛 `MaterializationError`，绝不静默返回 0。

零新增第三方依赖。
"""

import os

CONTRACT_VERSION = "workspace-materialization@1"

# ---- 失败码（与 Phase 3A checkpoint 的 fail-closed 清单一一对应）----
WORKSPACE_MISSING = "WORKSPACE_MISSING"
WORKSPACE_NOT_WRITABLE = "WORKSPACE_NOT_WRITABLE"
REQUIRED_INPUT_MISSING = "REQUIRED_INPUT_MISSING"
PATH_ESCAPE = "PATH_ESCAPE"
DECLARED_DELIVERABLE_MISSING = "DECLARED_DELIVERABLE_MISSING"
EMPTY_DELIVERABLE_SET = "EMPTY_DELIVERABLE_SET"
DUPLICATE_DELIVERABLE = "DUPLICATE_DELIVERABLE"
INVALID_PATH = "INVALID_PATH"

FAILURE_CODES = (WORKSPACE_MISSING, WORKSPACE_NOT_WRITABLE, REQUIRED_INPUT_MISSING,
                 PATH_ESCAPE, DECLARED_DELIVERABLE_MISSING, EMPTY_DELIVERABLE_SET,
                 DUPLICATE_DELIVERABLE, INVALID_PATH)

OWNERSHIP = {
    "workspace_creation": "harness",
    "input_seed": "harness",
    "output_production": "worker",
    "deliverable_discovery": "runtime",
    "submission_construction": "runtime",
    "review_decision": "review_gate",
}

_PROBE = ".materialization-probe"


class MaterializationError(Exception):
    """带机械失败码的物化错误。`code` ∈ FAILURE_CODES。"""

    def __init__(self, code, detail, **extra):
        super().__init__("%s: %s" % (code, detail))
        self.code = code
        self.detail = detail
        self.extra = extra

    def as_dict(self):
        d = {"ok": False, "contract": CONTRACT_VERSION, "code": self.code,
             "detail": self.detail}
        d.update(self.extra)
        return d


def normalize_rel(rel):
    """canonicalize：统一分隔符、去掉 './'、拒绝空与非法字符。返回相对路径。"""
    if rel is None:
        raise MaterializationError(INVALID_PATH, "路径为空（None）")
    s = str(rel).replace("\\", "/").strip()
    if not s:
        raise MaterializationError(INVALID_PATH, "路径为空字符串")
    if "\x00" in s:
        raise MaterializationError(INVALID_PATH, "路径含 NUL 字节")
    while s.startswith("./"):
        s = s[2:]
    s = s.lstrip("/")
    parts = [p for p in s.split("/") if p not in ("", ".")]
    if not parts:
        raise MaterializationError(INVALID_PATH, "路径归一化后为空: " + repr(rel))
    if any(p == ".." for p in parts):
        raise MaterializationError(PATH_ESCAPE, "路径含 '..': " + repr(rel))
    return "/".join(parts)


def resolve_inside(root, rel):
    """把相对路径解析进 root 之内；逃逸即 PATH_ESCAPE。"""
    norm = normalize_rel(rel)
    real_root = os.path.realpath(root)
    p = os.path.realpath(os.path.join(real_root, norm))
    if p != real_root and not p.startswith(real_root + os.sep):
        raise MaterializationError(PATH_ESCAPE, "路径逃出 workspace: " + norm)
    return p


def _assert_writable(root):
    probe = os.path.join(root, _PROBE)
    try:
        with open(probe, "w", encoding="utf-8") as f:
            f.write("probe")
        os.remove(probe)
    except OSError as e:
        raise MaterializationError(WORKSPACE_NOT_WRITABLE,
                                   "workspace 不可写: %s (%s)" % (root, e)) from e


def prepare(root, *, task_id, seed_source=None, required_inputs=(), into=None,
            must_exist=True):
    """harness 侧：建立/校验 workspace，播种输入，校验必需输入已落地。

    返回 {ok, contract, ownership, task_id, workspace_root, input_root,
          seeded_files, required_inputs, verified_inputs}。

    fail-closed：
      WORKSPACE_MISSING       root 不存在（must_exist=True）或不是目录
      WORKSPACE_NOT_WRITABLE  root 不可写
      REQUIRED_INPUT_MISSING  seed_source 不存在/为空，或 required_inputs 有缺
      INVALID_PATH / PATH_ESCAPE  路径非法或逃逸
    """
    if must_exist and not os.path.isdir(root):
        raise MaterializationError(WORKSPACE_MISSING, "workspace 不存在或不是目录: " + str(root))
    if not os.path.isdir(root):
        try:
            os.makedirs(root, exist_ok=True)
        except OSError as e:
            raise MaterializationError(WORKSPACE_MISSING,
                                       "无法建立 workspace: %s (%s)" % (root, e)) from e
    _assert_writable(root)

    input_root = normalize_rel(into) if into else None
    seeded = []
    if seed_source is not None:
        src = os.path.realpath(seed_source)
        if not os.path.isdir(src):
            raise MaterializationError(
                REQUIRED_INPUT_MISSING, "seed_source 不存在或不是目录: " + str(seed_source))
        for base, _dirs, files in os.walk(src):
            for name in sorted(files):
                full = os.path.join(base, name)
                rel = os.path.relpath(full, src).replace("\\", "/")
                target = (input_root + "/" + rel) if input_root else rel
                dst = resolve_inside(root, target)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(full, "rb") as fsrc, open(dst, "wb") as fdst:
                    fdst.write(fsrc.read())
                seeded.append(target)
        if not seeded:
            raise MaterializationError(
                REQUIRED_INPUT_MISSING,
                "seed_source 存在但没有任何文件可播种（0 个）: " + str(seed_source))

    missing = []
    verified = []
    for rel in required_inputs:
        target = (input_root + "/" + normalize_rel(rel)) if input_root else normalize_rel(rel)
        p = resolve_inside(root, target)
        if os.path.isfile(p) and os.path.getsize(p) > 0:
            verified.append(target)
        else:
            missing.append(target)
    if missing:
        raise MaterializationError(
            REQUIRED_INPUT_MISSING,
            "必需输入未落地或为空: " + ", ".join(sorted(missing)),
            missing_inputs=sorted(missing))

    return {"ok": True, "contract": CONTRACT_VERSION, "ownership": OWNERSHIP,
            "task_id": task_id, "workspace_root": os.path.realpath(root),
            "input_root": input_root, "seeded_files": sorted(seeded),
            "required_inputs": [normalize_rel(x) for x in required_inputs],
            "verified_inputs": sorted(verified)}


def discover(root, declared, *, output_root=None, require_output=True):
    """runtime 侧：**只读**发现并校验 Worker 产出的 deliverable。

    不创建、不修改任何文件；只回答"声明的交付物是否真的存在且唯一"。

    fail-closed：
      INVALID_PATH               声明路径非法
      PATH_ESCAPE                声明路径逃逸 / output_root 逃逸
      DUPLICATE_DELIVERABLE      同一声明出现多次（归一化后相同）
      DECLARED_DELIVERABLE_MISSING  声明存在但文件缺失或为空
      EMPTY_DELIVERABLE_SET      声明的交付物集合为空（require_output=True）
    """
    if require_output and not [d for d in (declared or []) if str(d).strip()]:
        raise MaterializationError(EMPTY_DELIVERABLE_SET,
                                   "声明的交付物集合为空（契约要求有产物）")

    out_root = normalize_rel(output_root) if output_root else None
    seen, discovered = set(), []
    for d in (declared or []):
        if not str(d).strip():
            continue
        target = (out_root + "/" + normalize_rel(d)) if out_root else normalize_rel(d)
        if target in seen:
            raise MaterializationError(DUPLICATE_DELIVERABLE, "交付物重复声明: " + target)
        seen.add(target)
        p = resolve_inside(root, target)
        if not os.path.isfile(p) or os.path.getsize(p) == 0:
            raise MaterializationError(
                DECLARED_DELIVERABLE_MISSING,
                "声明的交付物缺失或为空: " + target, missing=[target])
        discovered.append({"declared": str(d), "normalized": target,
                           "bytes": os.path.getsize(p)})

    if require_output and not discovered:
        raise MaterializationError(EMPTY_DELIVERABLE_SET, "没有任何合法交付物被产出")

    return {"ok": True, "contract": CONTRACT_VERSION, "ownership": OWNERSHIP,
            "declared_deliverables": [str(d) for d in (declared or []) if str(d).strip()],
            "discovered_deliverables": discovered,
            "normalized_relative_paths": [x["normalized"] for x in discovered],
            "output_root": out_root, "count": len(discovered)}

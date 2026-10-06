"""Phase 4A — PROJECT RUNNER V1（canonical project entry）。

职责（**只有**这些）：
  1. 把 source project materialize 到 **run-scoped 隔离 workspace**：<run_root>/<run_id>/workspace
  2. 生成 deterministic baseline manifest + digest
  3. 复用 canonical 控制链跑任务：Orchestrator → WorkerRuntime → ReviewGate → derive_run_status
  4. 比较 baseline vs 最终 workspace，产出 project-diff.json / project-diff.patch / project-result.json
  5. 断言 **source project 未被修改**

**不做**（永久边界）：
  - 不创建第二套 terminal authority（终态只来自 derive_run_status）
  - 不直接 claim / 不直接 mark DONE / 不绕过 ReviewGate
  - 不 auto-apply 回 source（AUTO_APPLY_TO_SOURCE = False）
  - 本阶段 max_active_workers = 1（串行）
  - 不做 ProjectGate / ManagerJudge / auto merge / dynamic replanning
"""

import hashlib
import io
import json
import os
import shutil
import time

CONTRACT_VERSION = "project-runner@1"
AUTO_APPLY_TO_SOURCE = False
MAX_ACTIVE_WORKERS = 1


# ---------------------------------------------------------------- 工具

def sha256_file(path):
    with io.open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def digest_tree(root):
    """deterministic tree digest：相对路径排序 + 每文件 sha256。"""
    items = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            p = os.path.join(dirpath, name)
            rel = os.path.relpath(p, root).replace("\\", "/")
            items.append({"relative_path": rel, "sha256": sha256_file(p),
                          "size": os.path.getsize(p)})
    items.sort(key=lambda x: x["relative_path"])
    blob = json.dumps(items, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return items, hashlib.sha256(blob).hexdigest()


def snapshot(root):
    """{rel_path: sha256} 快照，用于 diff。"""
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in filenames:
            p = os.path.join(dirpath, name)
            out[os.path.relpath(p, root).replace("\\", "/")] = sha256_file(p)
    return out


# ---------------------------------------------------------------- workspace

class ProjectWorkspace:
    """run-scoped 隔离 workspace：每个 run_id 一个目录，绝不共用。"""

    def __init__(self, run_root, run_id):
        self.run_root = os.path.abspath(run_root)
        self.run_id = run_id
        self.run_dir = os.path.join(self.run_root, run_id)
        self.workspace = os.path.join(self.run_dir, "workspace")
        self.artifacts = os.path.join(self.run_dir, "artifacts")

    def materialize(self, source_project_path):
        """复制 source → 隔离 workspace。返回 baseline 信息。

        workspace **不由** source 目录复用；每次 materialize 前清空本次 workspace。
        """
        src = os.path.abspath(source_project_path)
        if not os.path.isdir(src):
            raise ValueError("source_project_path 不是目录: " + src)
        if os.path.abspath(self.workspace) == src:
            raise ValueError("workspace 不得等于 source project")
        os.makedirs(self.run_dir, exist_ok=True)
        os.makedirs(self.artifacts, exist_ok=True)
        if os.path.isdir(self.workspace):
            shutil.rmtree(self.workspace)
        shutil.copytree(src, self.workspace)
        items, digest = digest_tree(self.workspace)
        manifest = {"contract": CONTRACT_VERSION, "run_id": self.run_id,
                    "source_path": src, "workspace_path": self.workspace,
                    "materialized_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "file_count": len(items), "files": items,
                    "baseline_digest": digest}
        p = os.path.join(self.artifacts, "baseline-manifest.json")
        with io.open(p, "w", encoding="utf-8", newline="\n") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=2)
        return manifest


# ---------------------------------------------------------------- diff

def compute_diff(baseline_files, final_root):
    before = {f["relative_path"]: f["sha256"] for f in baseline_files}
    after = snapshot(final_root)
    created = sorted(set(after) - set(before))
    deleted = sorted(set(before) - set(after))
    modified = sorted(k for k in set(before) & set(after) if before[k] != after[k])
    return {"created_files": created, "modified_files": modified,
            "deleted_files": deleted,
            "before_hash": {k: before[k] for k in sorted(set(before) & (set(after) | set(deleted)))},
            "after_hash": {k: after[k] for k in sorted(set(after))},
            "counts": {"created": len(created), "modified": len(modified),
                       "deleted": len(deleted)}}


def render_patch(baseline_files, final_root):
    """无需 .git 的 deterministic diff 文本（逐文件 before/after 摘要）。"""
    before = {f["relative_path"]: f["sha256"] for f in baseline_files}
    after = snapshot(final_root)
    lines = ["# project-diff  (project-runner@1, deterministic, 不依赖 .git)"]
    for k in sorted(set(before) | set(after)):
        b, a = before.get(k), after.get(k)
        if b is None:
            lines.append("+ create %s  sha256=%s" % (k, a[:16]))
        elif a is None:
            lines.append("- delete %s  sha256=%s" % (k, b[:16]))
        elif a != b:
            lines.append("~ modify %s  %s -> %s" % (k, b[:16], a[:16]))
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- runner

def run_project(*, objective, source_project_path, run_root, run_id,
                env_builder=None, steps=6, pack="legacy"):
    """执行一次 project run。

    env_builder(workspace, run_dir, artifacts_dir) -> dict，必须提供 canonical
    控制链所需的：{"orchestrator": <canonical Orchestrator 实例>}。
    默认（生产中）由调用方注入；**本模块不新建第二套 orchestration**。
    """
    ws = ProjectWorkspace(run_root, run_id)
    source_before = digest_tree(os.path.abspath(source_project_path))[1]
    manifest = ws.materialize(source_project_path)
    baseline_files = manifest["files"]

    if env_builder is None:
        raise ValueError("env_builder 必填：必须注入 canonical Orchestrator，"
                         "project_runner 不自行实现 orchestration")
    ctx = env_builder(workspace=ws.workspace, run_dir=ws.run_dir,
                      artifacts_dir=ws.artifacts)
    orch = ctx["orchestrator"]
    result = orch.run()
    terminal = (result or {}).get("outcome", {}).get("status")

    diff = compute_diff(baseline_files, ws.workspace)
    source_after = digest_tree(os.path.abspath(source_project_path))[1]
    source_untouched = (source_before == source_after)

    plan_digest = None
    scheme = os.path.join(ws.run_dir, "orchestration", "scheme.txt")
    if os.path.exists(scheme):
        plan_digest = sha256_file(scheme)

    _, final_digest = digest_tree(ws.workspace)
    out = {"contract": CONTRACT_VERSION, "run_id": run_id,
           "objective": objective,
           "objective_digest": hashlib.sha256(objective.encode("utf-8")).hexdigest(),
           "source_project_path": os.path.abspath(source_project_path),
           "workspace_path": ws.workspace,
           "baseline_digest": manifest["baseline_digest"],
           "final_workspace_digest": final_digest,
           "plan_digest": plan_digest,
           "canonical_terminal": terminal,
           "authority": "evidence_only",          # 不是 terminal authority
           "auto_apply_to_source": AUTO_APPLY_TO_SOURCE,
           "max_active_workers": MAX_ACTIVE_WORKERS,
           "source_digest_before": source_before,
           "source_digest_after": source_after,
           "source_untouched": source_untouched,
           "diff": diff,
           "workspace_unique_per_run": (ws.workspace ==
                                        os.path.join(ws.run_root, run_id, "workspace")),
           "created_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    with io.open(os.path.join(ws.artifacts, "project-diff.json"), "w",
                 encoding="utf-8", newline="\n") as f:
        json.dump(diff, f, ensure_ascii=False, indent=2)
    with io.open(os.path.join(ws.artifacts, "project-diff.patch"), "w",
                 encoding="utf-8", newline="\n") as f:
        f.write(render_patch(baseline_files, ws.workspace))
    with io.open(os.path.join(ws.artifacts, "project-result.json"), "w",
                 encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, indent=2, default=str)
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Phase 4A Project Runner V1")
    ap.add_argument("--objective", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--run-root", required=True)
    ap.add_argument("--run-id", required=True)
    a = ap.parse_args()
    raise SystemExit("project_runner 需要 canonical env_builder 注入；"
                     "命令行入口由 Phase 4A integration harness 提供")

# ---- RECURSIVE_MATERIALIZATION_ALLOWED 修复（fail-closed，canonical path） ----

class RecursiveMaterializationRefused(RuntimeError):
    """run_root 落在 source tree 内部 ⇒ 拒绝（否则输出会成为自己的输入）。"""


def assert_materialization_not_recursive(source_project_path, run_root):
    """canonical path 判断：run_root 不得等于、也不得位于 source tree 之内。"""
    src = os.path.realpath(os.path.abspath(str(source_project_path or "")))
    dst = os.path.realpath(os.path.abspath(str(run_root or "")))
    if not src or not dst:
        raise RecursiveMaterializationRefused("EMPTY_PATH: source/run_root 必须非空")
    if dst == src or dst.startswith(src + os.sep):
        raise RecursiveMaterializationRefused(
            "RECURSIVE_MATERIALIZATION_REFUSED: run_root(%s) 位于 source(%s) 之内；"
            "materialize 会把输出变成输入" % (dst, src))
    return True


_run_project_unguarded = run_project


def run_project(*args, **kwargs):                       # noqa: F811
    """带 fail-closed 递归守卫的 canonical 入口（语义与原来一致，仅新增一次拒绝）。"""
    src = kwargs.get("source_project_path")
    rr = kwargs.get("run_root")
    if args:
        src = args[0] if len(args) > 0 else src
        rr = args[1] if len(args) > 1 else rr
    if src is not None and rr is not None:
        assert_materialization_not_recursive(src, rr)
    return _run_project_unguarded(*args, **kwargs)

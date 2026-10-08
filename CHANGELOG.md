# 变更日志

只记**对外可见**的变化（口径、数字、物质性内容）。内部排障与驱动折腾不在本文件。

## 2026-10 修订

| 日期 | 内容 |
|---|---|
| 2026-10-08 | **rev9**：加入鸿蒙模拟器运行证据（真编/装机/前台/离线演示渲染 + 服务端访问记录），新增证据页与两张截图 |
| 2026-10-08 | **rev9.1**：修正 ``.gitignore`` 造成的证据缺口，把**真编 HAP 产物**（``evidence/entry-default-unsigned.hap``）与 **run-once 审计流水**（``evidence/run-logs/run-once-audit.jsonl``）等纳入仓库；``MANIFEST`` 刷新为 ``FROZEN_REV9_1``（66 文件 / 849.5 KB） |
| 2026-10-08 | 双向同步：AtomGit 与 GitCode 的 ``main``/``codex/l4-submission-hardening`` 均为 ``d4cc635``，标签 ``bridge-channel-v1.0-verified`` / ``v0.1.0`` 两端齐备 |
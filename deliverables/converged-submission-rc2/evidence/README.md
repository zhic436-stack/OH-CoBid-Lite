证据文件索引（rev9.1）

- entry-default-unsigned.hap / ohcobid-lite-terminal.hap ， 真编产物（hvigorw assembleHap，BUILD SUCCESSFUL，89.3KB）。因 ohos-app/entry/build/ 被 .gitignore 忽略，故复制入包作为硬证据。
- harmonyos-offline-demo.png ， 鸿蒙设备（HarmonyOS 7.0.0 设备镜像）离线演示真实渲染：24/24 · 900 · 1 对 6 · 170.0 对 1413.4 + 6 行真实对比条。
- harmonyos-app-home.png ， App 图标出现在鸿蒙桌面（安装成功）。
- run-logs/run-once-audit.jsonl ， 守卫端点 /api/run-once 审计流水。
- run-logs/e2e.jsonl · e2e.log · l4_cross_device.jsonl ， 端到端与跨设备运行流水。
- run-logs/BUILD.log ， 鸿蒙构建日志。



## 为什么要把这些文件复制到这里（2026-10-08 踩坑记录）

- 根 `.gitignore` 的 `logs/` 会匹配**任意层级**名为 `logs` 的目录；`ohos-app/.gitignore` 忽略 `entry/build/`（HAP 产物所在）。
- 因此运行日志与 HAP 会被**静默挡在提交之外**，而 `git status` 反而显示工作区干净 ， 只看工作区会误以为"已经入库"。
- 做法：凡需作为证据入库的文件，复制到本目录（日志统一放 `run-logs/`，不要用 `logs` 作目录名），提交后再用 `git ls-tree -r HEAD -- <path>` 逐个点检。
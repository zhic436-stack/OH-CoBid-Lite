
## 发布前脱敏（安全审计）
- 规则：`sk-*` / `Bearer *` / `api_key:` 值一律替换为 `REDACTED-CREDENTIAL`
- 命中并已脱敏的文件：
  - `engine\worker-provider-retry-provenance.json`
- 仓库其余部分同规则扫描命中：无
- 仍排除：`.env`（凭据文件本身）；`__pycache__`/`.pytest_cache`（构建垃圾）

## 被 .gitignore 挡下的本地运行痕迹（是否补入的判定）
- 路径：['engine/.project_memory/', 'engine/canary/2-2/2-2-real-canary-20260928/logs/', 'engine/canary/2-2A/2-2A-real-canary-20260928/logs/', 'engine/canary/2-2C/2-2C-real-canary-20260928/logs/', 'engine/results/phase3b-r1/freeze-probe-run/logs/', 'engine/results/phase3b-r1/smoke-run-root/logs/']
- 凭据扫描命中：无
- 判定：`engine/.project_memory/` 属工具状态目录，不发布；其余 `logs/` 若扫描无命中则作为运行证据补入。

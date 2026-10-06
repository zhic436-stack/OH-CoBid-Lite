
## 发布前脱敏（安全审计）
- 规则：`sk-*` / `Bearer *` / `api_key:` 值一律替换为 `REDACTED-CREDENTIAL`
- 命中并已脱敏的文件：
  - `engine\worker-provider-retry-provenance.json`
- 仓库其余部分同规则扫描命中：无
- 仍排除：`.env`（凭据文件本身）；`__pycache__`/`.pytest_cache`（构建垃圾）

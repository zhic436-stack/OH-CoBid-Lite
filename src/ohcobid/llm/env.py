"""极简 ``.env`` 读取。

**为什么不引入 python-dotenv**：本项目刻意把依赖控制在标准库内——协议层与实验层
要能在任何环境（包括设备侧）复现，多一个依赖就多一处不确定性。
我们只需要 ``KEY=VALUE`` 这一种语法，自己解析十来行就够。

**凭据纪律**：本模块只负责"读取"，绝不打印、绝不写日志。
调用方（尤其日志与 trace）不得输出取到的值。
"""

from __future__ import annotations

import os
from pathlib import Path


def load_env_file(path: str | Path = ".env") -> dict[str, str]:
    """读取 ``KEY=VALUE`` 形式的配置文件；文件不存在时返回空字典。

    支持 ``#`` 注释与空行，不处理引号与转义——因为这个文件由我们自己写。
    """
    target = Path(path)
    if not target.exists():
        return {}

    values: dict[str, str] = {}
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip()
    return values


def get_setting(
    name: str, *, default: str | None = None, env_file: str | Path = ".env"
) -> str | None:
    """取值顺序：**真实环境变量 > .env 文件 > 默认值**。

    环境变量优先，方便在 CI 或临时实验里覆盖凭据而不改动文件。
    """
    from_environment = os.environ.get(name)
    if from_environment:
        return from_environment
    return load_env_file(env_file).get(name) or default

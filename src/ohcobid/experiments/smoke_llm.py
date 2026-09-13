"""真实模型连通性冒烟。

    PYTHONPATH=src python -m ohcobid.experiments.smoke_llm                   # 试一次调用
    PYTHONPATH=src python -m ohcobid.experiments.smoke_llm --list-models     # 列出可用模型

**只发一次请求**，用来确认凭据、``base_url`` 与模型名是否正确。

为什么要单独做成入口：真实 API 的问题（key 失效、模型名写错、网络不通）必须在正式实验
之前暴露出来，否则会在跑了几百次调用之后才发现全是 error。这里一次调用就能定位。

``--list-models`` 对**中转站**尤其重要：它聚合多家厂商的模型，必须先知道有哪些模型名
可用，否则"给不同 Agent 配不同模型"就无从谈起。

未配置凭据时直接退出并提示，不会崩溃——实验仍可退回离线 mock。
本命令的输出**不含任何凭据**。
"""

from __future__ import annotations

import argparse

from ..llm import build_from_env
from ..llm.env import get_setting
from ..llm.openai_compatible import list_models

DEFAULT_PROMPT = "计算 22 + 89 的结果。只需输出数字。"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="真实模型连通性冒烟")
    parser.add_argument("--prompt", default=DEFAULT_PROMPT)
    parser.add_argument("--env-file", default=".env")
    parser.add_argument("--model", default=None, help="覆盖模型名")
    parser.add_argument(
        "--list-models", action="store_true", help="只列出服务端可用模型，不做调用"
    )
    args = parser.parse_args(argv)

    if args.list_models:
        try:
            models = list_models(env_file=args.env_file)
        except Exception as exc:  # noqa: BLE001 - 探测失败就是结论
            print(f"列模型失败: {exc}")
            return 2
        base_url = get_setting("OHCOBID_LLM_BASE_URL", env_file=args.env_file)
        print(f"base_url: {base_url}")
        print(f"共 {len(models)} 个模型：")
        for name in models:
            print(f"  {name}")
        return 0

    client = build_from_env(env_file=args.env_file, model=args.model)
    if client is None:
        print(
            "未找到凭据（OHCOBID_LLM_API_KEY 或 DEEPSEEK_API_KEY）。\n"
            "请在 .env 中配置（可从 .env.example 复制），或继续使用离线 mock。"
        )
        return 1

    print(f"模型: {client.model}")
    print(f"base_url: {client.base_url}")

    response = client.complete(args.prompt)
    if not response.ok:
        print(f"调用失败: {response.error}")
        return 2

    print(f"回答: {response.text.strip()}")
    print(f"用量: {response.usage.to_dict()}")
    print(f"延迟: {response.latency_ms:.0f} ms")
    print("连通性正常。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

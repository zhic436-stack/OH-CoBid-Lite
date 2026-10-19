# 参与与反馈

- 提交规范、代码风格与测试要求见 [`CONTRIBUTING.md`](CONTRIBUTING.md)。
- 安全问题请按 [`SECURITY.md`](SECURITY.md) 的方式报告，不要开在公开 issue 里。
- 提 issue 请带上：命令、期望、实际输出，以及 `git rev-parse --short HEAD`。
## 本地测试环境

仓库零运行时依赖（`dependencies = []`），pytest 只在 `dev` 可选依赖里，因此**不需要安装项目本身**。

```bash
# 全量离线测试（需要带 pytest 的解释器）
python -m pytest -q

# 仓库体检（死链 / 必需媒体引用 / 提交包清单一致性 / 占位符 / 大文件）
python tools/check_links.py
```

注意两点：

1. **`tools/check_links.py` 的"提交包清单一致性"是致命项**——改动了 `deliverables/converged-submission-rc2/` 下的文件后，
   必须重算 `MANIFEST.json`，否则体检会失败。
2. 若你的环境里 `python -m pytest` 报 `No module named pytest`，说明用的是没装开发依赖的解释器；换用装了 `pytest>=8` 的那个即可
   （本机记录：`D:\python\python.exe` 带 pytest 9.1.1）。
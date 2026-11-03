# 参与与反馈

- 提交前跑 `python tools/presubmit.py`（48 项，零 API）；它不过就不要提 PR。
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

### 跑全量测试会"很慢"，不是挂死

`tests/test_bridge_channel_evidence.py` 里有一组测试会启动子进程并 `communicate(timeout=120)`，
它们在**没有本地桥 peer** 的机器上会一直等到超时。所以：

```bash
# 只想快速验证（推荐，20 秒超时 + 首个失败即停）
python -m pytest -q

# 想跑完整 363 项（本机实测 153 秒；其中有 7 个测试真的要等 5~25 秒，属正常）
python -m pytest -q
```

**不要给全量加 `--timeout`**：Windows 上 `pytest-timeout` 的 thread 法会卡在 `threading._handle.join()` 不返回，整个套件会看起来像挂死（我们实测过）。`pytest-timeout` 留在 dev 依赖里只是备用，别写进主命令。 # 注：不要加 --timeout，Windows 上 pytest-timeout 会卡在 join 不返回

### 跑真实模型实验：不要用 `--limit 0`

实测 `--limit 0`（一次跑全量）会卡在网络等待里不动；用**切片数据集 + `--limit N`** 分批跑则稳定：

```bash
# 稳定写法：每次 3-4 题，分多个切片文件
python -m ohcobid.experiments --real --env-file .env \
  --tasks datasets/slice_4_6.json --seeds 1 --limit 3 --no-debate --output-dir results/hard-b2
```

判断"跑完"的依据是输出目录里出现 `e2e.json`，不是进程还在不在。

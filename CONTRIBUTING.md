# 参与与反馈

## 提交之前

跑一次：

```bash
python tools/presubmit.py        # 54 项闸门，约 190 秒，零 API
```

它不过就不要提 PR。这条命令覆盖死链、数字一致性、表述口径、全量测试。

提 issue 请带上：完整命令、期望输出、实际输出，以及 `git rev-parse --short HEAD`。
安全问题按 [`SECURITY.md`](SECURITY.md) 的方式报告，不要开在公开 issue 里。

## 本地环境

仓库零运行时依赖（`dependencies = []`），pytest 只在 `dev` 可选依赖里，
**不需要安装项目本身**。

```bash
python -m pytest -q              # 全量离线测试（需要带 pytest 的解释器）
python tools/check_links.py      # 仓库体检：死链 / 必需媒体 / 占位符 / 大文件
```

若 `python -m pytest` 报 `No module named pytest`，说明用的是没装开发依赖的解释器。
本机记录：`D:\python\python.exe`（3.13.14，pytest 9.1.1）可用。

### 全量测试慢，但不是挂死

`tests/test_bridge_channel_evidence.py` 里有一组测试会启动子进程并 `communicate(timeout=120)`，
在没有本地桥 peer 的机器上会等到超时。889 项测试本机实测约 160 秒，属正常。

**不要给全量测试加 `--timeout`**：Windows 上 `pytest-timeout` 的 thread 法会卡在
`threading._handle.join()` 不返回，整个套件看起来像挂死。`pytest-timeout` 留在 dev 依赖里只是备用。

### 跑真实模型实验：不要用 `--limit 0`

实测 `--limit 0`（一次跑全量）会卡在网络等待里；用**切片数据集 + `--limit N`** 分批跑则稳定：

```bash
python -m ohcobid.experiments --real --env-file .env \
  --tasks datasets/slice_4_6.json --seeds 1 --limit 3 --no-debate --output-dir results/hard-b2
```

判断「跑完」的依据是输出目录里出现 `e2e.json`，不是进程还在不在。

## 验证纪律

这几条是 L3 复盘时总结的（详见 [`docs/engineering/RETROSPECTIVE.md`](docs/engineering/RETROSPECTIVE.md)），
后续每次验证都按它们走。

1. **错误码按字面走到底。** 错误码指名了失败类别时（如 `HC_ERR_JSON_FAIL`），
   先做该类别的**最小可判定检查**（打印载荷并用解析器验一遍），再去动其它变量。
   不要用「换个端口/参数再试」代替可判定实验。
2. **源码当契约前先证明同源。** 确认版本宏、日志字符串或符号表与被测产物对得上。
   本项目镜像内的 deviceauth 是 `security_device_auth-OpenHarmony-v3.1.2-Release` + openEuler 补丁，
   **不是**社区 master。
3. **先分清产品失败与包装失败。** 脚本/管道的退出码、被截断的输出、超时窗口都可能制造假失败。
   自动化脚本的每条断言都要能追溯到真实状态。
4. **结论绑定证据。** 任何级别（L1/L2/L3/L4）的结论必须指向具体证据文件与验收脚本；
   严格区分「服务启动」「骨架已写」「已通过运行验证」三种说法。
5. **边界不许越界表述。** QEMU 上的 openEuler Embedded DSoftBus 兼容栈 **不等于** OpenHarmony 兼容栈验证（非真机）；
   `JoinLNN` 定向成功 **不等于** CoAP 发现可用。
6. **改签名先 grep 调用点。** 包括验收脚本这类「工具代码」，它的调用点也在 `tests/` 里。

## 几条硬边界

- 不重跑、不改动现有 900-run 主实验（G0/G1/G2/G3 + 消融），不把连通性结果混进统计口径。
- 工作区常有并发会话，避免 `git reset --hard` / `git checkout --` / `git clean` 这类会丢改动的操作。
- 不提交 `.env`、令牌、私钥。

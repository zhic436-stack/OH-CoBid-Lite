# 提交前闸门（pre-commit hook）

## 一句话

**这个仓库有三套自动检查，但「记得跑」不是机制。**
装上这个 hook 之后：**跑不过就提交不了。**

## 装了什么

`tools/git-hooks/pre-commit` —— 每次 `git commit` 前依次跑：

| 顺序 | 检查 | 失败时 |
| --- | --- | --- |
| 1/3 | `python tools/preflight.py --strict` | 拒绝提交，打印末 20 行 |
| 2/3 | `python tools/check_links.py` | 拒绝提交 |
| 3/3 | `python tools/check_claim_consistency.py` | 拒绝提交 |

## 安装

```bash
sh tools/git-hooks/install.sh
```

## 实测：它真的拦得住

2026-10-25 用一个故意写坏的文件验证过：

做法：新建一个临时文档，里面放一条**指向不存在文件**的 markdown 链接，
`git add` 后尝试提交，观察是否被拒；之后清理。

结果：

```
[pre-commit] 2/3 死链
[pre-commit] ✗ 有死链
  修完再提交；确实要跳过：git commit --no-verify
→ 提交被拒绝（exit != 0）
```

> 这里不写出那条链接的字面形式 —— 因为 `tools/check_links.py` 会把它当成真链接，
> 然后这个文档自己就变成死链源（第一次写这个文档时就踩了：hook 当场把它拦下来了）。

## 两个踩过的坑（都写进 hook 里了）

### ① 不能只靠 `command -v python`

Windows 上 `python` 经常命中 **Microsoft Store 的占位程序** —— 跑起来只打印
`Python was not found; run without arguments to install from the Microsoft Store`。

**后果**：hook 以为 Python 在，检查实际没跑，然后**误判失败**（或更糟：静默通过）。

**修法**：候选列表里逐个**试跑** `-c "import sys; sys.exit(0 if sys.version_info[0]==3 else 1)"`，
只有真能跑的才算找到。候选顺序：
`$DSH_PY` → `D:/python/python.exe` → `python3` → `python`。

### ② 裸 sh 里没有 `tail`

git hook 跑在一个精简的 sh 环境里，`tail` 可能不在 PATH。
用 `python -c "...print('\n'.join(lines[-20:]))"` 代替。

## 跳过

```bash
git commit --no-verify
```

**慎用。** 这个 hook 存在的唯一理由就是「有一次我跳过了，然后红灯进了主干」。

## 为什么不是 CI

仓库里没有 CI 服务。**hook 是本地唯一能强制执行的闸门。**
它的局限也清楚：**只在装了 hook 的机器上生效**（`.git/hooks/` 不入库），
所以源文件放在 `tools/git-hooks/` 以便入库和复查。

## 测试没放进 hook 的原因

`python -m pytest tests/` 需要 **164 秒**。放进 pre-commit 会让每次提交都等三分钟，
**实际结果是大家开始用 `--no-verify`** —— 那比没有 hook 更糟。
测试放在提交前手动跑（`python -m pytest tests/ -q`）。**没有一个 `run-tests.ps1`** ——
以前这里写着「如后续添加」，但给出一条路径就等于留了个假的。

---

## 两道闸，不是一道（2026-10-25 补）

**pre-commit 只跑快检查，故意不跑测试。** 代价在 2026-10-25 暴露了一次：

> 有个提交带着**失败的测试**进了主干
> （`tests/test_l4_gateway_relay.py` 的偶发端口撞号），
> **因为 pre-commit 看不见测试。**

所以拆成两道：

| 闸 | 何时 | 跑什么 | 耗时 |
| --- | --- | --- | --- |
| `.git/hooks/pre-commit` | 每次提交 | preflight / 死链 / 表述一致性 | **~0.6 s** |
| **`tools/presubmit.py`** | **推送前** | 上面三样 **+ 全量测试** | **~165 s** |

### 用法

```bash
python tools/presubmit.py          # 全跑（推送前用这个）
python tools/presubmit.py --fast   # 只跑快检查（等同 pre-commit）
```

退出码 0 = 全绿；非 0 会打印「**不要推送**」。

### 实测

```
$ python tools/presubmit.py
======================================================================
推送前闸门
======================================================================
  [preflight --strict] ... OK (0.1s)
  [死链] ... OK (0.3s)
  [表述一致性] ... OK (0.1s)
  [全量测试] ... OK (165.0s)
----------------------------------------------------------------------
[结论] ✓ 全部通过（4 项，共 165.5s）
       现在可以推：git push origin HEAD:main
```

**失败路径也验过**：人为制造一个死链后

```
  [死链] ... FAIL (2.7s)
[结论] ✗ 1 项未过：死链
       **不要推送。**
→ exit=1
```

### 它不会替你推送

**只检查，不 push** —— 推不推是人的决定。

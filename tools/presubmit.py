# -*- coding: utf-8 -*-
"""推送前的完整闸门：preflight + 死链 + 表述一致性 + **全量测试**。

## 为什么需要它（而不是把它塞进 pre-commit）

`.git/hooks/pre-commit` 只跑三样快检查（约 5 秒），**故意不跑测试** ——
全量测试要 160+ 秒，放进每次提交会让所有人开始用 `git commit --no-verify`，
那比没有 hook 更糟。

**代价是**：2026-10-25 有一次提交带着一个失败测试进了主干
（`tests/test_l4_gateway_relay.py` 的偶发端口撞号），
因为 pre-commit 看不见测试。

**所以拆成两道闸**：

| 闸 | 何时 | 跑什么 | 耗时 |
|---|---|---|---|
| `pre-commit` | 每次提交 | preflight / 死链 / 表述一致性 | ~5 s |
| **`presubmit.py`** | **推送前** | 上面三样 **+ 全量测试** | ~170 s |

## 用法

```bash
python tools/presubmit.py          # 全跑
python tools/presubmit.py --fast   # 跳过测试（等同 pre-commit 那三道）
```

退出码 0 = 全绿，可以推。非 0 = 有红，**不要推**。

## 它不会替你推送

这个脚本**只检查，不 push** —— 推不推是人的决定。
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

CHECKS = [
    ("preflight --strict", [sys.executable, "tools/preflight.py", "--strict"]),
    ("死链", [sys.executable, "tools/check_links.py"]),
    ("表述一致性", [sys.executable, "tools/check_claim_consistency.py"]),
    ("头条数字", [sys.executable, "tools/verify_headline_numbers.py"]),
    # 原生层：frame_codec.c 的宿主测试。纯函数，本机几毫秒跑完，
    # 不需要鸿蒙 SDK 或模拟器 —— 改了 C 代码立刻就知道有没有改坏。
    # 原生层：三套宿主测试。纯代码，本机几秒跑完，不需要鸿蒙 SDK 或模拟器。
    ("原生宿主测试", [sys.executable, "tools/test_native_host.py"]),
    # 同一批测试再过一遍 ASan + UBSan：越界、use-after-free、未定义行为。
    # 验证过它真能抓（注入堆越界 / 整数溢出 / 空指针解引用，三类全部报出）。
    ("原生消毒器", [sys.executable, "tools/test_native_host.py", "--sanitize"]),
    # 跨文档计数一致性：同一个概念在不同文档里必须同一个数。
    # 第 20 轮发现三处过期（测试数 265/271、结构检查 87/105/109）而没有任何检查在守。
    # 跑**完整模式**（含硬检查）。原来的 --dist 跳过全部硬检查，
    # 却照样打印「✓ 硬检查全过」—— 空转的绿灯比红灯更糟。
    # 硬检查会跑 verify-structure / test_native_host / pytest --collect-only，
    # 合计约 10s，换掉一个假绿，值得。
    ("跨文档计数", [sys.executable, "tools/check_number_consistency.py"]),
    # ── 2026-10-27 新增：**防「新工具烂掉」** ────────────────────────────
    #
    # 这一天加了 5 个工具（形式化 / 对抗测试 / 安全定价 / 鸿蒙任务集 / 现场演示），
    # 全都**没接进任何闸门**。那意味着：改一次数据结构，它们会静默失效，
    # 而没有任何东西会发现 —— 这正是「有却没用上」的另一种形态。
    #
    # 所以这里加两步。**注意它们守的是「还能不能跑」，不是「数字好不好」**：
    #   · adversarial_suite / safety_utility 是**度量**工具，
    #     检出率低不代表坏了，所以只看它们**退出码为 0**（说明没崩）；
    #   · check_ohos_tasks 有真判据（题目有没有约束力），所以它是**真闸门**，
    #     退出码 2 = 有题错了 → 这里会 FAIL。
    ("鸿蒙任务集自检", [sys.executable, "tools/check_ohos_tasks.py"]),
    ("安全定价可复算", [sys.executable, "tools/safety_utility.py", "--json"]),
    ("对抗测试可复算", [sys.executable, "tools/adversarial_suite.py", "--json"]),
    ("McNemar 可复算", [sys.executable, "tools/mcnemar_test.py", "--glob",
                        "results/hetero-B-s1/e2e.json"]),
    # 两根演示脚本：**它们是要在现场跑的**，跑不起来比没有更糟。
    # 这里只验「能不能跑完」，不看输出好不好看。
    # 证据索引覆盖：docs/ 里的证据类文档有没有进 deliverables/。
    # 2026-10-27 连续发现三处「跑通了但没写」——现有闸门一条都抓不到。
    ("证据索引覆盖", [sys.executable, "tools/check_evidence_coverage.py", "--strict"]),
    # 过期文件链接：改了材料不改链接 = 没改。
    # 2026-10-27 栽了三次（PPT、版本号、证据），所以把「谁指向它」也变成可检查的：
    # docs/superseded.json 登记被取代的文件，任何未标注为留档的链接都报。
    ("过期链接", [sys.executable, "tools/check_superseded.py", "--strict"]),
    # 版本号一致性：同一份材料里两个运行时版本号会让人怀疑「他们自己都不知道跑在什么上」。
    # 6.0.0.1 是命题目标版本，材料里提到它是边界声明，不参与比较。
    ("版本号一致", [sys.executable, "tools/check_version_consistency.py", "--strict"]),
    # 文档自己声明的计量值（「实际 N 字符」）要用脚本真数一遍。
    # 2026-10-27 报名文案的字符数全是猜的，而正文还写着「给实际字符数」。
    ("声明的计量值", [sys.executable, "tools/check_declared_counts.py", "--strict"]),
    # 文档骨架：编号连续性 + 交叉引用。
    # 这个仓库把「编号错位」栽了两次（PPT 模板 3.3 撞号、作品简介 6.3.1 挂错父节），
    # 而内容都对、数字都对 —— 任何查数字的闸门都抓不到。
    ("文档骨架", [sys.executable, "tools/check_doc_structure.py", "--strict"]),
    # 实现规模：作品简介 §九 那组数曾经两个月没更新（写了 620 / 101,634，
    # 实测 644 / 107,587）。少算自己的工作量，和虚报一样不可取。
    ("实现规模", [sys.executable, "tools/count_code.py", "--check"]),
    # **闸门的闸门**：给每道闸门注入一个坏样本，确认它真的会红。
    # 这个仓库栽过两次「闸门不可靠」（假绿 / 假红），两种都让人不再信任闸门。
    # 它跑得快（< 2s），但要把注入的临时文件清干净 —— 脚本自己负责。
    ("闸门的闸门", [sys.executable, "tools/meta_gate_check.py", "--brief"]),
    # PPT 文字溢出估算：本机没有 LibreOffice 渲染不了，只能按字号与框宽估。
    # 它抓到过东西（造一份小框塞长文的测试，需要 12.13in / 框高 0.40in，报出）。
    ("PPT 文字溢出", [sys.executable, "tools/check_deck_layout.py", "--strict"]),
    ("现场演示可跑", [sys.executable, "tools/demo_live.py"]),
    # 证据可重算：诚实重算必须全通过，且**篡改的证书必须被拒**。
    # 只验「能通过」不够 —— 一个只会说「全部通过」的校验器没有说服力，
    # 所以这条带 --tamper。
    ("证据可重算", [sys.executable, "tools/verify_evidence.py", "--tamper"]),
    # 安全配置 ↔ 实际部署路径：声明了安全就必须真的被套上。
    # 这条查的是「声明与生效之间有没有桥」，不是「签名实现了没有」。
    ("安全配置一致", [sys.executable, "tools/check_security_wiring.py", "--brief"]),
    # 端侧协商逻辑：在 Node 里跑真的 .ets 源码。
    # 本机没有模拟器在跑，所以「能编译」是唯一的自动保证 —— 而编译通过不等于判得对。
    ("端侧逻辑", [sys.executable, "tools/check_device_logic.py"]),
    # 跨设备两类证据不能拼成一句：端点与链路都不同（原生App+TCP桥 / 兼容栈+DSoftBus）。
    # 这个仓库真的拼过一次（README 一格并排列了桥与 DSoftBus run），所以要有闸门。
    ("跨设备不拼接", [sys.executable, "tools/check_cross_device_claims.py", "--strict"]),
    # 跨实现一致性：同一条规则、同一份答案，Python 与 ArkTS 必须同一个结论。
    # 「两边都有代码」不等于「两边行为一致」—— 这条一比就抓到过真分叉。
    ("跨实现一致", [sys.executable, "tools/check_conformance.py"]),
    # **说全了没有**：每条核心主张，作品简介与 PPT 里都得有。
    # 现有闸门查「说的对不对」，查不出「该说的没说」——第 56 轮就这么漏了三块内容。
    ("核心主张覆盖", [sys.executable, "tools/check_deck_coverage.py", "--strict"]),
    # 展示 PPT 是纯图片导出，文字只存在于「备注页 + 图片 alt」里，
    # 而这两样都是可以被图片重导冲掉的。内容源在 tools/deck-content.json，
    # 这条闸门盯「PPT 里的文字是否还等于源」—— 冲掉了就红，跑一次
    # `python tools/apply_deck_text.py` 补回去。
    # 形态上是「可恢复的检查」，不是「不可恢复的损失」。
    ("PPT 文字与源同步", [sys.executable, "tools/apply_deck_text.py", "--check"]),
    # 表格列数：一行比表头少一格会让末尾空白，多一格会丢内容 ——
    # 两种都不报错，只让读者看到残缺的表。2026-11-04 全仓扫出 49 处。
    ("表格列数一致", [sys.executable, "tools/check_table_columns.py", "--strict"]),
    # 提交就绪度：必需文档在不在、PPT 是不是当前版、有没有误提交凭据。
    #
    # 2026-11-04 加：这条原先**不在**闸门里，由 `submission_status.py` 单独调用。
    # 结果是「50 项全绿」与「submission_ready=False」同时成立 ——
    # 它当时对纯图片 PPT 判「旧稿」（只读了可见文本框，见 _ppt_text 的注释）。
    # **最重要的那条检查，不能在闸门外。** 耗时 0.2 秒。
    ("提交就绪度", [sys.executable, "tools/check_submission.py"]),
    # README 的格式预算（行数 / 加粗 / 破折号 / 角落引号 …）。
    #
    # 2026-11-05 加：这条**一直不在闸门里**，靠人记得手动跑。
    # 结果是「预算 320 行」这个约束实际上没人守 —— 我为了压回 320 行
    # 反复折腾了五六轮，而闸门从来没替我拦过。
    # **写在文档里的约束，背后要有一条会自动跑的检查。**
    ("README 格式预算", [sys.executable, "tools/readme_style_check.py", "--strict"]),
    # 脚本里不许写死本机绝对路径。仓库里曾有 33 个脚本写 `D:\OH-CoBid-Lite`，
    # 本机跑得好好的，别人 clone 到别的盘就全失效 —— 而且失效方式不统一：
    # 有的 FileNotFoundError，有的**静默写到别的地方**。
    # 最难受的是 `tools/merge_h20.py`：它是 REPRODUCE.md 里写的复现命令。
    ("脚本无本机路径", [sys.executable, "tools/check_script_paths.py", "--strict"]),
    # 检查器引用的输入文件必须存在。
    #
    # 2026-11-05 加：`check_pitch_timing.py` 里的讲稿路径在 e673a29 之后就失效了，
    # 于是那条检查**一直在「跳过」，从来没真的查过讲稿**。
    # 另有 4 个检查器把路径放在列表里，文件没了就静默不扫，退出码仍是 0。
    # **一道「找不到文件就不查」的闸门，和没有这道闸门一样。**
    ("检查器输入存在", [sys.executable, "tools/check_checker_inputs.py", "--strict"]),
    # 真机缺口台账：引的路径要存在、引的数要有出处、缺口要与别处登记一致。
    # **这份文档的全部价值是可核对 —— 引错了就等于没有。**
    ("真机缺口台账", [sys.executable, "tools/check_device_gap_ledger.py", "--strict"]),
    # **评委跑得出来的命令，输出里不许有未渲染 markdown。**
    # PPT 上写着「三件能当场核对的事」—— 敲下去看到一行 `**` 就露馅了。
    ("终端输出干净", [sys.executable, "tools/check_console_output.py", "--strict"]),
    # **看交付件里装的到底是什么**，而不是「文件在不在」。
    # 2026-10-28 查出：交付的 HAP 是两天前编的、连原生库都没有。
    ("交付件新鲜度", [sys.executable, "tools/check_hap_freshness.py", "--strict"]),
    # **文档里写的命令，对应的文件存在吗。** 查链接查不到这一层。
    # 2026-10-28 抓到一条 `python tools/run_e2e.py` —— 那个工具根本不存在。
    ("文档命令存在", [sys.executable, "tools/check_doc_commands.py", "--strict"]),
    # 文档里反引号写的**仓库内路径**（results/ src/ docs/ ...）存在吗。
    # 这类路径 check_links 管不到 —— 2026-10-28 一次扫出 5 处真错。
    ("文档路径存在", [sys.executable, "tools/check_doc_paths.py", "--strict"]),
    # **根因闸门**：三次「闸门验的是工作区」的坑（规模数 / 分母 / 文档路径），
    # 不再逐个补 git 检查，而是一条盯着「有没有未跟踪的源文件」。
    # 放在最后：前面都过了，才提醒你「先把这些提交了再来」。
    # 工程文档覆盖：`protocol/` 下每个模块都要写进 项目文档.md。
    # 加固阶段加的 6 个模块曾经一个都没写 —— 评委读到的架构是旧的。
    ("工程文档覆盖", [sys.executable, "tools/check_module_docs.py", "--strict"]),
    # **同一指标在所有文档里必须同值。** 第 77/78 轮两次人工发现（18 vs 30、32 vs 23）
    # 之后加的 —— 它们有同一个可自动化的形状，不该再靠读。
    ("指标口径一致", [sys.executable, "tools/check_metric_uniformity.py", "--strict"]),
    # 文档里写的「N 项闸门」必须等于实际会跑的项数。
    # 2026-10-28 查出四个文档写了四个不同的数（27 / 29 / 36 / 37），真值是 37。
    ("闸门数一致", [sys.executable, "tools/check_gate_count.py", "--strict"]),
    # App 从快照 JSON 里读的字段，在 JSON 里存在吗。
    # 2026-10-28 查出 Index.ets 读 `mean_tokens ?? m.tokens`，而快照里叫
    # `mean_total_tokens` —— 于是成本表**每一行 token 都显示 0.0**，还不报错。
    ("快照字段对得上", [sys.executable, "tools/check_snapshot_fields.py", "--strict"]),
    # 五分钟讲述稿的时长估算。**不加 --strict**：超时是「要不要删字」的判断，
    # 不是「代码坏了」—— 报出来让人自己决定，不挡提交。
    ("讲述稿时长", [sys.executable, "tools/check_pitch_timing.py"]),
    # 交付用的 docx 不能比同名 md 旧。2026-10-28 查出它旧了一天多 ——
    # 而仓库里**没有生成脚本**，只能手工维护，所以必然漂移。
    ("docx 不比 md 旧", [sys.executable, "tools/make_docx.py", "--check"]),
    # **DOCX 正文里到底写了什么**（外部评审 2026-10-31 要求）。
    # `make_docx --check` 只比对源 md 有没有变，不检查产物写的是什么。
    ("DOCX 正文口径", [sys.executable, "tools/check_docx_content.py", "--strict"]),
    # **端侧判定不许读标准答案**（2026-10-31 加）。
    # 原来的自查是 `grep expected AnswerValidator.ets` —— 返回 10 处，
    # 其中 2 处在 `numeric_exact` / `string_exact` 分支里（本来就该读），
    # 而它们离 `knapsack_dp` 只有十几行。**评委会读成「你说的不对」。**
    # 改成精确数 `verifyKnapsack` 里的 `rule.expected`，输出一个数。
    ("判定不读标准答案", [sys.executable, "tools/check_no_expected_read.py", "--strict"]),
    # **签名包必须先过 verify-app，每一套 hap-sign-tool 都要说 success。**
    # 2026-10-29 踩过：我用较新的 jar 签，外部评审用较旧的 jar 验——验不过。
    # 「只在签它的那套工具上验过」不算验过。
    ("签名包验得过", [sys.executable, "tools/check_hap_signature.py", "--strict"]),
    # **文档里的 HAP 哈希必须指向真实存在的包。**
    # 2026-10-29 一天里栽了两次：先写坏包的哈希，改完又漏了别处的旧哈希。
    ("HAP 哈希指向真包", [sys.executable, "tools/check_hap_hashes.py", "--strict"]),
    # **产物里的关键文案必须在。** 防的是「改了源码没重编 / 重编了没重签」——
    # 2026-10-30 副标题改了一行、BUILD SUCCESSFUL、装上去还是旧文案，编译没红。
    ("产物文案没落后", [sys.executable, "tools/check_hap_strings.py", "--strict"]),
    # **阻断阈值必须落在平台区内**（外部评审第 2 条）。
    # 不是断言「等于 0.6」，而是断言「它不在断崖上」——
    # 阈值一改、数据一变，这条会红，提醒重新看敏感性。
    ("阻断阈值在平台区内", [sys.executable, "tools/threshold_sensitivity.py"]),
    # **框架资源不退化**（外部评审第 10 条）。上限刻意宽松（实测 5–8 倍），
    # 只抓**数量级**退化（比如某次改动把 O(n) 变成 O(n²)），不卡性能。
    ("资源不退化", [sys.executable, "tools/bench_resource.py", "--check"]),
    ("工作区无未跟踪", [sys.executable, "tools/check_worktree_clean.py", "--strict"]),
    # 不读标准答案的校验能力：把「结构性保证」与「检出能力」分开量。
    # 它会自检「不读答案的门不该比读答案的门更严」，逻辑反了就退出 1。
    ("不读答案的校验", [sys.executable, "tools/no_expected_baseline.py"]),
    ("安全演示可跑", [sys.executable, "tools/demo_secure.py", "--brief"]),
]
TESTS = ("全量测试", [sys.executable, "-m", "pytest", "tests/", "-q"])


def run(name: str, cmd: list[str]) -> tuple[bool, float]:
    started = time.perf_counter()
    print(f"  [{name}] ...", end="", flush=True)
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    elapsed = time.perf_counter() - started
    rc = proc.returncode
    # 退出码 2 = **环境缺件**（工具链/依赖），不是检查失败。
    # 两者必须分开：评委会在一台没装 C 编译器的机器上跑，
    # 看到「未过 · 不要推送」会以为项目坏了，而实际只是工具链不具备。
    # 但「跳过」必须是**响亮的**（打印 ⚠ + 原因），不能像之前那样静默。
    # ⚠️ **不能把「退出码 2」一律当成「环境缺件」。**
    #
    # 2026-10-28 实测：`check_evidence_coverage.py --strict` 用 2 表示「有未引用的
    # 证据文档」—— 那是**真失败**。而这里曾经 `skipped = (rc == 2)`，
    # 于是它被静默降级成 SKIP，结论还打「✓ 全部通过」。
    #
    # **一个把失败降级成跳过的闸门，比没有闸门更糟。**
    #
    # 改法：只有工具**自己打印了 `[跳过]`** 才算跳过（`test_native_host.py` 就是这么做的）。
    # 别的工具用 2 表示真失败，就老老实实报 FAIL。
    _out = (proc.stdout or "") + (proc.stderr or "")
    skipped = (rc == 2) and ("[跳过]" in _out)
    ok = (rc == 0)
    print(f" {'OK' if ok else ('SKIP' if skipped else 'FAIL')} ({elapsed:.1f}s)")
    if skipped:
        lines = [ln for ln in _out.splitlines() if ln.strip()]
        for ln in lines[-8:]:
            print("      " + ln)
        return ok, elapsed, ["SKIP: " + (lines[-1].strip() if lines else "环境缺件")]
    if not ok:
        tail = (proc.stdout or "") + (proc.stderr or "")
        all_lines = [ln for ln in tail.splitlines() if ln.strip()]
        # 先打印「哪个用例挂了」—— 那是最有用的信息，
        # 而「最后 15 行」经常只是进度条和耗时统计。
        # （2026-10-26：一次偶发失败里，我用 Tail 看输出没看到失败用例名，
        #   误以为工具没打印。其实打印了，只是被摘要行埋在中间。）
        failed = [ln for ln in all_lines
                  if ln.lstrip().startswith(("FAILED", "ERROR")) or " failed" in ln or " error" in ln]
        if failed:
            print("      ---- 失败用例 ----")
            for ln in failed[:20]:
                print("      " + ln.strip())
            print("      ---- 输出末尾 ----")
        for ln in all_lines[-10:]:
            print("      " + ln)
        # 把「首个失败项」也带出去 —— 上层要把它塞进结论行，
        # 这样无论调用者怎么截输出（Select-Object -Last 3、tail -3），
        # 都不会把最要紧的那条信息截掉。
        return ok, elapsed, (failed[:3] if failed else all_lines[-2:])
    return ok, elapsed, []


def main(argv: list[str]) -> int:
    fast = "--fast" in argv
    print("=" * 70)
    print("推送前闸门" + ("（--fast：跳过测试）" if fast else ""))
    print("=" * 70)

    results: list[tuple[str, bool]] = []
    skipped: list[str] = []
    total = 0.0
    details: dict[str, list[str]] = {}
    for name, cmd in CHECKS:
        ok, sec, detail = run(name, cmd)
        results.append((name, ok))
        if detail and str(detail[0]).startswith("SKIP:"):
            skipped.append(name)
        elif not ok:
            details[name] = detail
        total += sec

    if not fast:
        ok, sec, detail = run(*TESTS)
        results.append((TESTS[0], ok))
        if detail and str(detail[0]).startswith("SKIP:"):
            skipped.append(TESTS[0])
        elif not ok:
            details[TESTS[0]] = detail
        total += sec

    print("-" * 70)
    # 跳过的项**不是失败**，但必须在结论里显式出现 —— 不能静默。
    if skipped:
        print(f"[跳过] {len(skipped)} 项：{'、'.join(skipped)}")
        print("       原因：本机缺工具链/依赖（不是检查失败，也不是仓库问题）")
        print("       前置依赖：C 编译器（zig/gcc/clang 任一）· python-docx")
        print("       装上之后再跑一次，这几项才会计入结论。")
    # 跳过的项不计入「未过」—— 但它们已经在上面显式打印过了，不是静默。
    bad = [n for n, ok in results if not ok and n not in skipped]
    if bad:
        # 结论行自带首个失败项 —— 截到只剩一行也看得见是什么挂了。
        first = details.get(bad[0], [])
        hint = ""
        if first:
            hint = "（首个：" + first[0].strip()[:90] + "）"
        print(f"[结论] ✗ {len(bad)} 项未过：" + "、".join(bad) + hint)
        print("       **不要推送。**")
        # 其余失败项再各给一行
        for n in bad:
            for d in details.get(n, [])[:3]:
                print(f"       · {n}: {d.strip()[:100]}")
        return 1
    tail = f"，{len(skipped)} 项因缺工具链跳过" if skipped else ""
    print(f"[结论] ✓ 全部通过（{len(results) - len(skipped)} 项，共 {total:.1f}s{tail}）")
    print("       现在可以推：git push origin HEAD:main")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

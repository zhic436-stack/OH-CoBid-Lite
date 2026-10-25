/**
 * ⚠️ **这个文件已经不是实现了 —— 它只是一个指针。**
 *
 * 2026-10-26 发现：这里原本放着一份 469 行的 `DSoftBusGateway`，
 * 而**真正进构建图、装机运行、并跑通跨设备 A→B 协商的是**：
 *
 *     ohos-app/ohcobid-framework/src/main/ets/DSoftBusGateway.ets   （833 行）
 *
 * 两份的关键差别：
 *   - 本文件（469 行）是早期版本，停在「未编译、未上机」，含 7 处 `待核对` 标记；
 *   - framework 里那份（833 行）已编译（BUILD SUCCESSFUL）、装进模拟器（state #FOREGROUND）、
 *     并跑通设备发起的 A→B 协商（B 用本地 MT19937 算 Bid 回传、跨设备 VDR 闭环
 *     `lock_disputed`、与 Python 独立验算 `diff_count = 0`）。
 *
 * **保留这个文件而不是直接删除**，是因为仓库里有几份文档曾经指向它
 * （`DISTRIBUTED-DEMO-PLAN` / `FIVE-LAYER-STACK` / `FRAMEWORK-LAYER` /
 *  `INNOVATION-LAYER` / `REVIEW-10-RESPONSE`）—— 那些引用已在 2026-10-26 全部
 * 改指 framework 那份。留着这个路标，是为了让从旧文档或旧链接过来的人
 * 一眼看到「实现搬到哪了」，而不是以为代码丢了。
 *
 * 见 `docs/C14-C15-DUAL-EMULATOR-RESULT.md` 与 `results/device-initiated-p2p.json`。
 */
export const MOVED_TO: string =
  'ohos-app/ohcobid-framework/src/main/ets/DSoftBusGateway.ets';

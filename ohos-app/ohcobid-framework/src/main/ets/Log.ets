/**
 * 统一日志（GLM 清单 D-20：HiLog 全面替换 console）。
 *
 * **为什么要换**：`console.error` 在 hilog 里的 tag 是框架自动生成的（`JSAPP` 等），
 * 无法按业务过滤。2026-10-25 实测，排查网关问题时
 * `hilog | grep ohcobid` **一条我们的日志都抓不到** —— 只能靠系统组件（DHDM）的日志倒推。
 *
 * 换成本模块后：
 *   hdc shell "hilog -x" | grep -i ohcobid     # 就能抓到全部业务日志
 *
 * **domain**：0xC0B1（OH-CoBid 的拼音缩写），范围 0x0000–0xFFFF。
 * **format 必须用 %{public}s**：不带 `{public}` 的占位符在 release 版会被脱敏成 `<private>`。
 */
import hilog from '@ohos.hilog';

/** 业务域，按 `hilog -x | grep C0B1` 可过滤 */
export const LOG_DOMAIN: number = 0xC0B1;

/** 错误日志 */
export function logE(tag: string, msg: string): void {
  hilog.error(LOG_DOMAIN, tag, '%{public}s', msg);
}

/** 信息日志 */
export function logI(tag: string, msg: string): void {
  hilog.info(LOG_DOMAIN, tag, '%{public}s', msg);
}

/** 警告日志 */
export function logW(tag: string, msg: string): void {
  hilog.warn(LOG_DOMAIN, tag, '%{public}s', msg);
}

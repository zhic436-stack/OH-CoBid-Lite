/**
 * 应用事件上报（GLM D-22 / D-24）。
 *
 * ## 前四次为什么失败
 *
 * 我在 `@ohos.hiAppEvent.d.ts` 里找 `write` 的签名，看到的是
 * `write(eventName: string, eventType: EventType, keyValues: object)`
 * —— 于是以为要传三个参数。**但那是旧版 d.ts。**
 *
 * 新版 `@ohos.hiviewdfx.hiAppEvent.d.ts:485` 的签名是
 * `write(info: AppEventInfo): Promise<void>`，`AppEventInfo` 定义在同文件的 `:398`：
 *
 * ```
 * interface AppEventInfo {
 *   domain: string;
 *   name: string;
 *   eventType: EventType;   // FAULT=1 / STATISTIC=2 / SECURITY=3 / BEHAVIOR=4
 *   params: object;         // ← 注意是 object，不是某个具体接口
 * }
 * ```
 *
 * **第四次尝试时我把 `params` 声明成了 `EventParams`**（一个具体类），
 * 与接口要求的 `object` 不符 —— 这很可能就是当时那条
 * `arkts-no-untyped-obj-literals` 的真因（ArkTS 把不匹配的类型报成了字面量问题）。
 *
 * 这次：`params` 声明成 `object`，用 `new` 出实例再赋值，**全程不写对象字面量**。
 */
import { hiAppEvent } from '@kit.PerformanceAnalysisKit';
import { logE, logI } from './Log';

/** 应用自定义事件域。必须字母开头、字母数字下划线、不以下划线结尾。 */
export const APP_EVENT_DOMAIN: string = 'OHCOBID';

/**
 * 三类业务事件名。事件名最长 48 字符，字母/数字/下划线/美元符。
 *
 * **只保留真的会被上报的三个。** 一开始写了四个（多一个 `TIMEOUT`），
 * 但实际调用点只有三处 —— 多出来的那个就是死代码，删掉。
 * 「对端联系不上」在业务上属于 **DISCONNECT**，不另设 TIMEOUT。
 */
export class OhcobidEvents {
  /** 网关启动、发现已发出（App 起来时的第一件事） */
  static readonly APP_START: string = 'OHCOBID_APP_START';
  /** 对端不可达（探测重试耗尽） */
  static readonly DISCONNECT: string = 'OHCOBID_DISCONNECT';
  /** 产生了一条 VALIDATED 的异议 */
  static readonly OBJECTION: string = 'OHCOBID_OBJECTION';
  /** 判定为 lock_disputed（有阻断级异议） */
  static readonly LOCK_DISPUTED: string = 'OHCOBID_LOCK_DISPUTED';
}

/** 事件参数载体。参数名最长 32 字符，值可为 string/number/boolean/数组。 */
export class OhcobidEventParams {
  message_id: string = '';
  device_id: string = '';
  reason: string = '';
  elapsed_ms: number = 0;
}

/**
 * `AppEventInfo` 的载体。
 *
 * **`params` 声明成 `object`** —— 与 SDK 接口逐字一致。
 * 声明成 `OhcobidEventParams` 会导致类型不匹配（第四次失败的可能原因）。
 */
export class OhcobidEventInfo {
  domain: string = APP_EVENT_DOMAIN;
  name: string = '';
  eventType: hiAppEvent.EventType = hiAppEvent.EventType.BEHAVIOR;
  params: object = new OhcobidEventParams();
}

/**
 * 上报一条业务事件。
 *
 * **失败不抛异常**：事件上报是旁路，不能因为它失败而影响主流程。
 */
export function reportEvent(name: string, params: OhcobidEventParams): void {
  const info = new OhcobidEventInfo();
  info.name = name;
  info.params = params;
  hiAppEvent.write(info as hiAppEvent.AppEventInfo)
    .then((): void => {
      logI('appevent', 'reported ' + name);
    })
    .catch((e: Error): void => {
      logE('appevent', 'report ' + name + ' failed: ' + e.message);
    });
}

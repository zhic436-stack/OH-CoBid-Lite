/**
 * OH-CoBid-Lite 交互终端 · 入口 Ability（Stage 模型）
 *
 * ## 2026-10-26 改：网关在 App 启动时自动起，不再等用户点进某个页面
 *
 * 原来 `BridgeServer.start()` 只在 `pages/DistributedDemo` 的 `aboutToAppear` 里调用
 * （`DistributedDemo.ets:90`）。后果是：**App 起来但停在 `pages/Index` 时，网关根本没启动** ——
 * 没有 `startDiscovering`、没有桥监听、也不会有任何业务日志。
 *
 * 这既让现场演示多一步（必须点进那个页面），也让「App 起来了」和「网关起来了」
 * 变成两件事 —— 排查时很难分清。
 *
 * 网关本质上是常驻后台服务，**跟着 App 生命周期起**才对。
 *
 * ## 2026-10-27 改：**先申请权限，再起网关**
 *
 * 这是上面那次改动埋下的 bug。设备上的实测日志：
 *
 *     E A0c0b1/gateway: startDiscovering failed (继续启动桥): Permission verification failed
 *
 * 根因：`ohos.permission.DISTRIBUTED_DATASYNC` 是 **user_grant** 权限 ——
 * `module.json5` 里声明只代表「我要用」，**运行时还得让用户同意一次**。
 * 而那个运行时申请原先只写在 `DistributedDemo` 的页面里 ——
 * 用户不点进那个页面走一遍，权限就没批下来，
 * 于是 `onWindowStageCreate` 里起的网关一调 `startDiscovering` 就被系统拒。
 *
 * 顺序是：**先申请，拿到结果，再起网关**。
 * 申请失败也不阻塞 UI —— 网关会走 TCP 桥那条路（`startDiscovering` 失败时本来就 fallback）。
 */
import UIAbility from '@ohos.app.ability.UIAbility';
import { logE, logI, BridgeServer } from '@ohcobid/framework';
import window from '@ohos.window';
import abilityAccessCtrl, { Permissions } from '@ohos.abilityAccessCtrl';
import { BusinessError } from '@ohos.base';

export default class EntryAbility extends UIAbility {
  /** 网关实例。放在 Ability 上，跟着 Ability 的生命周期走。 */
  private bridge: BridgeServer | null = null;

  async onWindowStageCreate(windowStage: window.WindowStage): Promise<void> {
    windowStage.loadContent('pages/Index', (err) => {
      if (err.code) {
        logE('ability', `loadContent failed: ${JSON.stringify(err)}`);
      }
    });

    // ① 先要权限 —— 必须在起网关之前。用户拒绝或异常都不阻塞，网关会 fallback 到桥。
    const granted: boolean = await this.ensureDistributedPermission();
    logI('ability', `DISTRIBUTED_DATASYNC granted=${granted}`);

    // ② 再起网关
    const server = new BridgeServer(this.context);
    this.bridge = server;
    server.start()
      .then((): void => {
        logI('ability', 'bridge auto-start OK');
      })
      .catch((e: Error): void => {
        logE('ability', 'bridge auto-start failed: ' + e.message);
      });
  }

  /**
   * 请求 `DISTRIBUTED_DATASYNC`（user_grant）。
   *
   * @returns 是否已授予。**任何异常都返回 false，不抛** —— 调用方据此决定是否还能起网关。
   */
  private async ensureDistributedPermission(): Promise<boolean> {
    const perms: Permissions[] = ['ohos.permission.DISTRIBUTED_DATASYNC'];
    try {
      const atManager: abilityAccessCtrl.AtManager = abilityAccessCtrl.createAtManager();
      // 不标注返回类型：这个版本里 PermissionRequestResult 不挂在 abilityAccessCtrl 命名空间下。
      const res = await atManager.requestPermissionsFromUser(this.context, perms);
      let all: boolean = true;
      for (let i = 0; i < res.authResults.length; i++) {
        if (res.authResults[i] !== 0) {
          all = false;
        }
      }
      return all;
    } catch (e) {
      const err: BusinessError = e as BusinessError;
      logE('ability', `permission request failed: ${err.code} ${err.message}`);
      return false;
    }
  }

  onDestroy(): void {
    logI('ability', 'EntryAbility onDestroy');
    this.bridge = null;
  }
}

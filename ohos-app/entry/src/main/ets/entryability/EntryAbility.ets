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
 * 启动失败不阻塞 UI：`catch` 里只记日志，界面照常可用。
 */
import UIAbility from '@ohos.app.ability.UIAbility';
import { logE, logI, BridgeServer } from '@ohcobid/framework';
import window from '@ohos.window';

export default class EntryAbility extends UIAbility {
  /** 网关实例。放在 Ability 上，跟着 Ability 的生命周期走。 */
  private bridge: BridgeServer | null = null;

  onWindowStageCreate(windowStage: window.WindowStage): void {
    windowStage.loadContent('pages/Index', (err) => {
      if (err.code) {
        logE('ability', `loadContent failed: ${JSON.stringify(err)}`);
      }
    });

    // 网关自动启动（不阻塞 UI）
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

  onDestroy(): void {
    logI('ability', 'EntryAbility onDestroy');
    this.bridge = null;
  }
}

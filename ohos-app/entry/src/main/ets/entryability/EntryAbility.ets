/** OH-CoBid-Lite 交互终端 · 入口 Ability（Stage 模型） */
import UIAbility from '@ohos.app.ability.UIAbility';
import { logE } from '@ohcobid/framework';
import window from '@ohos.window';

export default class EntryAbility extends UIAbility {
  onWindowStageCreate(windowStage: window.WindowStage): void {
    windowStage.loadContent('pages/Index', (err) => {
      if (err.code) {
        logE('ability', `loadContent failed: ${JSON.stringify(err)}`);
      }
    });
  }
}

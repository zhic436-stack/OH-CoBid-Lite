/*
 * 第三方应用的最小示例。
 *
 * 这个工程**只做一件事**：证明 `@ohcobid/framework` 能被外部应用直接拿走用。
 * 全部代码就是下面的 import + 四个调用 —— 没有复制粘贴任何协议代码。
 */
import { codecSpeedup, nativeVdrWalkthrough, nativeServerBench, nativeAvailable } from '@ohcobid/framework';

@Entry
@Component
struct Index {
  @State lines: string[] = [];

  aboutToAppear(): void {
    if (!nativeAvailable()) {
      this.lines = ['原生层不可用'];
      return;
    }
    // ① 编解码对照：框架包里的 C 与 ArkTS 两套实现
    const speed: string = codecSpeedup(20000, 300);
    // ② 异议状态机：走一遍完整生命周期（含一次非法迁移）
    const vdr: string = nativeVdrWalkthrough();
    // ③ 并发吞吐
    const bench: string = nativeServerBench(4, 200);
    this.lines = [speed, vdr, bench];
  }

  build() {
    Column({ space: 18 }) {
      Text('第三方应用 · 只依赖 @ohcobid/framework').fontSize(30).fontWeight(FontWeight.Bold)
      Text('下面三行全部来自框架包，本工程没有一行协议实现').fontSize(18).fontColor('#666')
      ForEach(this.lines, (line: string) => {
        Text(line).fontSize(17).width('100%')
      }, (line: string) => line)
    }
    .width('100%')
    .height('100%')
    .padding(28)
    .alignItems(HorizontalAlign.Start)
    .justifyContent(FlexAlign.Center)
  }
}

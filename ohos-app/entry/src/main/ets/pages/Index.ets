/**
 * OH-CoBid-Lite 交互终端
 * =========================
 * 作用：把本机引擎的只读控制台（tools/dashboard_v2_server.py）显示在 HarmonyOS 终端上。
 * 口径：**协商与实验都跑在主机侧**；此终端只做交互与展示，不承担 Agent 计算。
 *
 * 用法：把下面的 CONSOLE_URL 改成你主机在局域网里的地址，例如 http://192.168.43.236:8001
 */
import web_webview from '@ohos.web.webview';

const DEFAULT_URL: string = 'http://192.168.43.236:8001';

@Entry
@Component
struct Index {
  private controller: web_webview.WebviewController = new web_webview.WebviewController();
  @State url: string = DEFAULT_URL;
  @State input: string = DEFAULT_URL;
  @State loaded: boolean = false;
  @State title: string = 'OH-CoBid-Lite 交互终端';

  build() {
    Column() {
      Row() {
        TextInput({ text: this.input, placeholder: 'http://<主机局域网IP>:8001' })
          .layoutWeight(1)
          .fontSize(14)
          .onChange((v: string) => { this.input = v; })
        Button('打开')
          .fontSize(14)
          .margin({ left: 8 })
          .onClick(() => { this.url = this.input; this.loaded = false; })
        Button('刷新')
          .fontSize(14)
          .margin({ left: 8 })
          .onClick(() => { this.controller.refresh(); })
      }
      .width('100%')
      .padding(12)

      Text(this.loaded ? ('已加载：' + this.url) : '正在连接主机控制台…（协商与实验运行于主机侧）')
        .fontSize(12)
        .fontColor('#4E6A82')
        .width('100%')
        .padding({ left: 12, bottom: 6 })

      Web({ src: this.url, controller: this.controller })
        .width('100%')
        .layoutWeight(1)
        .onPageEnd(() => { this.loaded = true; })
        .onErrorReceive(() => { this.loaded = false; })
    }
    .width('100%')
    .height('100%')
    .backgroundColor('#F9FFFF')
  }
}

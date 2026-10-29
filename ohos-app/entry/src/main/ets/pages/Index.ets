/**
 * OH-CoBid-Lite · HarmonyOS 交互终端（原生 ArkUI，不使用 Web 组件）
 * ==============================================================
 * 作用：连到**主机侧**运行的只读控制台（tools/dashboard_v2_server.py），
 *       用原生 UI 显示协商总览与访问留证。
 *
 * 口径（与仓库一致，不得改写）：
 *   · 协商与实验运行在主机侧；本终端只做交互与展示，不承担 Agent 计算。
 *   · 不声称 native OpenHarmony 端到端执行已验证。
 */
import http from '@ohos.net.http';
import router from '@ohos.router';
import resourceManager from '@ohos.resourceManager';
import common from '@ohos.app.ability.common';
import { distributedKVStore } from '@kit.ArkData';
import { Want } from '@kit.AbilityKit';
import util from '@ohos.util';
import { base, runOncePath, parseOverview, overviewLines } from '../common/contract';
import { nativeAvailable, nativeHello, nativeAdd, codecSelfTest, codecSpeedup,
  nativeServerStart, nativeServerStop, nativeServerStats, nativeVdrWalkthrough,
  nativeServerBench, encodeFrame, ReplyFrame, nativeServerPort,
  negotiate, defaultAgents, LocalAgent, AgentAnswer, TaskRule, KnapsackItem,
  NegotiationOutcome, EvidenceCertificate } from '@ohcobid/framework';

const DEFAULT_HOST: string = '10.0.2.2';
const DEFAULT_PORT: string = '8001';

interface BarsParams {
  title: string;
  rows: string[][];
}

interface CardParams {
  title: string;
  body: string;
}

interface Overview {
  transport?: string;
  agents?: string[];
  terminal?: Record<string, Object>;
  consensus?: Record<string, Object>;
  tasks?: Record<string, Object>;
}

@Entry
@Component
struct Index {
  @State host: string = DEFAULT_HOST;
  @State port: string = DEFAULT_PORT;
  @State status: string = '未连接';
  @State overviewText: string = '';
  @State agentsText: string = '';
  @State consensusText: string = '';
  @State accessText: string = '';
  @State loading: boolean = false;
  @State costRows: string[][] = [];
  @State taskLine: string = '';
  @State nativeText: string = '';
  @State serverText: string = '';
  @State vdrText: string = '';
  @State benchText: string = '';
  @State frameText: string = '';
  @State liveServerText: string = '未启动';
  @State kvText: string = '未测';
  @State llmNetText: string = '未测';
  /** 离线现场演示：整套协商在设备上跑完，**不联网、不接主机** */
  @State offlineText: string = '';
  @State offlineDecision: string = '未运行';

  /**
   * 原生层自检（NAPI → C）。
   *
   * 这不是装饰：它证明动态库在设备上真的被加载了、字符串与数值跨语言往返没坏。
   * 失败时不抛异常，把原因写进状态卡 —— 界面能显示「为什么没有原生能力」。
   */
  aboutToAppear(): void {
    if (!nativeAvailable()) {
      this.nativeText = '原生层未加载';
      return;
    }
    const s: string = nativeHello();
    const v: number = nativeAdd(20, 22);
    // P2 验收：同一串 body，C 与 ArkTS 编出来的帧逐字节比
    const cmp: string = codecSelfTest('[1,4]');
    const bench: string = codecSpeedup(100000, 300);
    this.nativeText = `${s} · add=${v} · 对照 ${cmp} · ${bench}`;
    /*
     * 起原生 TCP 服务端：port=0 让内核挑，拿回实际端口显示出来。
     *
     * 试过把它挪进 AppServiceExtensionAbility（界面关了服务还在），
     * 但这个模拟器镜像**不支持 appService 类型** ——
     * startAppServiceExtensionAbility 直接报 `Capability not support.`，
     * 加 exported: true 也一样。所以退回 UIAbility 内启动：
     * 服务端随界面存活，这是当前环境能做到的边界。
     * 详见 docs/NATIVE-LAYER.md 的「没做到的那一步」。
     */
    const port: number = nativeServerStart(0);
    this.serverText = port > 0 ? `服务端口 ${port}（随界面存活）` : '服务启动失败';
    // 原生侧走一遍异议生命周期（含一次故意的非法迁移）
    this.vdrText = nativeVdrWalkthrough();
    // 并发压测：8 连接 × 200 帧，全部在设备内完成
    this.benchText = nativeServerBench(8, 200);

    /*
     * ⚠️ 压测会 stop→start 一次服务端，**端口会变**。
     * 第 2 轮实测踩到：界面写着 35317，真端口是 38515，而 netstat 里 35317 根本不在监听。
     * 显示过期比不显示更糟 —— 它会让人去连一个死端口，然后误判「服务端挂了」。
     * 所以压测之后再读一次真端口。
     */
    const livePort: number = nativeServerPort();
    if (livePort > 0) {
      this.serverText = `服务端口 ${livePort}（随界面存活）`;
      this.liveServerText = `运行中 127.0.0.1:${livePort}\n`
        + `hdc fport tcp:20001 tcp:${livePort} 之后可从宿主机连入\n`
        + `发一帧 [4 字节大端长度][UTF-8] 即可，JSON 体会逐字节回显`;
    }

    /*
     * 走一遍**产品路径的编码函数**（就是 DSoftBusGateway 里那 3 个调用点用的同一个）。
     *
     * 这一步是上一轮欠的证据：之前只有基准测试证明 lib.encodeFrame 在设备上可用，
     * 没有证明「产品那一层真的会走原生」。这里直接调它，并在 NativeBridge 里
     * 打一次性日志「encodeFrame 走原生路径」—— 日志出现就说明接线生效了。
     */
    const probe: ReplyFrame = { kind: 'probe' };
    const frame: ArrayBuffer = encodeFrame(probe);
    const bytes: Uint8Array = new Uint8Array(frame);
    // 头 4 字节大端 = body 长度；帧总长 = 4 + body 长度
    const bodyLen: number = (bytes[0] << 24) | (bytes[1] << 16) | (bytes[2] << 8) | bytes[3];
    this.frameText = `产品路径 encodeFrame：帧长 ${bytes.length} 字节（头声明 ${bodyLen}）`;

    // 长驻服务端默认不启动 —— 由用户点按钮，便于观察「启动前 / 运行中 / 停止后」三种状态。
    this.liveServerText = '未启动（点「启动服务端」）';
    this.kvSelfTest();
    this.probeLlmEndpoint();
  }

  private base(): string {
    return base(this.host, this.port);
  }

  private async get(path: string): Promise<string> {
    const req = http.createHttp();
    try {
      const res = await req.request(this.base() + path, {
        method: http.RequestMethod.GET,
          expectDataType: http.HttpDataType.STRING,
        connectTimeout: 6000,
        readTimeout: 6000
      });
      return `${res.responseCode}` + '|' + `${res.result}`;
    } finally {
      req.destroy();
    }
  }

  private async refresh(): Promise<void> {
    // 诊断日志（2026-10-26）：这台的触摸注入不可用，只能用键盘 Enter 触发。
    // 触发后 NETSTACK 计数 > 0（说明请求真发了），但界面仍显示「未连接」，
    // 所以需要知道 refresh() 到底走到了哪一步。这几行 console.info 会进 hilog，
    // 用 `hilog -x | grep 'OHCOBID-'` 就能看。定位完可以删。
    this.loading = true;
    this.status = '连接中…';
    try {
      const raw = await this.get('/api/overview');
      const code = raw.split('|')[0];
      const body = raw.substring(raw.indexOf('|') + 1);
      if (code !== '200') {
        this.status = `主机返回 ${code}（检查地址与防火墙）`;
      } else {
        const o = JSON.parse(body) as Overview;
        this.status = '已连接 · ' + body.length + ' 字节';
        this.overviewText = `transport: ${o.transport ?? '-'}`;
        const agents = o.agents ?? [];
        this.agentsText = `agents: ${agents.length}${agents.length > 0 ? '  [' + agents.join(', ') + ']' : ''}`;
        const c = o.consensus ?? {};
        const keys = Object.keys(c);
        this.consensusText = keys.length > 0
          ? keys.map((k: string) => `${k}=${JSON.stringify(c[k]).replace(/"/g, '')}`).join('  ·  ')
          : 'consensus: -';
      }
    } catch (e) {
      this.status = `连接失败：${(e as Error).message}`;
      this.overviewText = '';
      this.agentsText = '';
      this.consensusText = '';
    }
    this.loading = false;
  }

  private async loadAccess(): Promise<void> {
    try {
      const raw = await this.get('/api/access-log');
      this.accessText = raw.substring(raw.indexOf('|') + 1).substring(0, 600);
    } catch (e) {
      this.accessText = `取证读取失败：${(e as Error).message}`;
    }
  }

  /** 离线演示：读取随包资源，设备无网也能展示真实快照 */
  private loadOffline(ctx: common.UIAbilityContext): void {
    try {
      const data = ctx.resourceManager.getRawFileContentSync('overview-snapshot.json');
      const text = new util.TextDecoder('utf-8').decodeWithStream(data);
      const o = JSON.parse(text) as Overview;
      this.status = '离线演示（随包真实快照，非实时）';
      this.overviewText = `transport: ${o.transport ?? '-'}`;
      const agents = o.agents ?? [];
      this.agentsText = `agents: ${agents.length}${agents.length > 0 ? '  [' + agents.join(', ') + ']' : ''}`;
      const c = o.consensus ?? {};
      const keys = Object.keys(c);
      this.consensusText = keys.length > 0
        ? keys.map((k: string) => `${k}=${JSON.stringify(c[k]).replace(/"/g, '')}`).join('  ·  ')
        : 'consensus: -';
    } catch (e) {
      this.status = `离线快照读取失败：${(e as Error).message}`;
    }
  }

  /** 在主机侧发起一次协商（固定命令、零 provider 调用；主机必须带 --allow-run 启动） */
  private async runOnce(): Promise<void> {
    this.status = '已请求主机发起一次协商…';
    try {
      const raw = await this.get(runOncePath());
      const code = raw.split('|')[0];
      const body = raw.substring(raw.indexOf('|') + 1);
      if (code === '403') {
        this.status = '主机未开放运行端点（需以 --allow-run 启动控制台）';
      } else if (code !== '200') {
        this.status = `发起失败，主机返回 ${code}`;
      } else {
        const r = JSON.parse(body) as Record<string, Object>;
        const audit = (r.audit ?? {}) as Record<string, Object>;
        this.status = `主机侧协商完成：exit_code=${audit.exit_code ?? '-'}`;
        this.accessText = JSON.stringify(audit).substring(0, 600);
        await this.refresh();
      }
    } catch (e) {
      this.status = `发起失败：${(e as Error).message}`;
    }
  }

  /** 离线：用随包快照渲染方法对比与任务清单（不联网、不调模型） */
  /** 读随包快照：方法对比 + 任务清单 */
  private loadOfflineData(ctx: common.UIAbilityContext): void {
    try {
      const costText = util.TextDecoder.create('utf-8')
        .decodeWithStream(ctx.resourceManager.getRawFileContentSync('cost-snapshot.json'));
      const cost = JSON.parse(costText) as Record<string, Object>;
      const methods = (cost.methods ?? cost) as Record<string, Object>;
      const rows: string[][] = [];
      Object.keys(methods).forEach((k: string) => {
        const m = methods[k] as Record<string, Object>;
        const calls = Number(m.mean_llm_calls ?? m.calls ?? 0);
        // **字段名要对上快照里的实际键。** 快照里叫 `mean_total_tokens`，
        // 原来写的是 `mean_tokens ?? m.tokens` —— 两个都不存在，于是 **每一行都显示 0.0**。
        // 2026-10-28 发现：没有闸门检查「App 读的字段在 JSON 里存在吗」，
        // 而这类错误在设备上表现为「表格有行、数字全是 0」，看着不像崩，更像没数据。
        const toks = Number(m.mean_total_tokens ?? m.mean_tokens ?? m.tokens ?? 0);
        rows.push([k, calls.toFixed(2) + ' 次', toks.toFixed(1)]);
      });
      this.costRows = rows;

      const taskText = util.TextDecoder.create('utf-8')
        .decodeWithStream(ctx.resourceManager.getRawFileContentSync('tasks-snapshot.json'));
      const tasks = JSON.parse(taskText) as Object[];
      this.taskLine = `随包任务清单：${tasks.length} 个任务（离线快照，非实时）`;
    } catch (e) {
      this.costRows = [];
      this.taskLine = `离线数据读取失败：${(e as Error).message}`;
    }
  }


  /**
   * **离线现场演示：整套协商在设备上跑完，不联网、不接主机。**
   *
   * 这是「装得上、断网能用」那道门的答案（外部评审 W1）：
   *
   *   三个确定性 Agent -> 端侧逐条判定答案 -> 一条异议带证据证书 -> lock_disputed
   *
   * **全部是设备内计算**：
   * - 竞价：`proposeBid` + 本地 MT19937（与 Python 逐位一致，A-4 已验证）
   * - 判定：`verifyAnswer`（规则在设备上跑，不读主机、不读 expected 以外的任何东西）
   * - 异议：`VdrStateMachine` 的合法迁移 + `EvidenceCertificate`
   * - 决策：`lock` / `lock_disputed` 由端侧规则决定
   *
   * **输入是固定常量**，所以每一次点都得到同一个结果 ——
   * 评委在真机上点一下，看到的是**算出来的**，不是读快照。
   */
  private runOfflineNegotiation(): void {
    try {
      // ① 任务规则：**背包题 —— 设备用 DP 从 items + capacity 重算最优，不读 expected**
      //
      // 外部评审 P1：原来是 expected='111' + numeric_exact，那还是恒等式
      // （设备读标准答案判标准答案）。现在 `expected` 故意留空，一行都不读。
      const rule = new TaskRule();
      rule.taskId = 'offline-demo';
      rule.ruleId = 'knapsack_dp';
      rule.ruleVersion = 'v1';
      rule.expected = '';              // **故意留空：它不该被读**
      rule.capacity = 45;
      const mkItem = (n: string, s: number, v: number): KnapsackItem => {
        const it = new KnapsackItem();
        it.name = n;
        it.size = s;
        it.value = v;
        return it;
      };
      rule.items = [
        mkItem('w1', 10, 45), mkItem('w2', 20, 70), mkItem('w3', 15, 30),
        mkItem('w4', 25, 80), mkItem('w5', 5, 20), mkItem('w6', 15, 60),
        mkItem('w7', 30, 90),
      ];

      // ② 三台设备上的三个 Agent（能力值不同 —— 异构现场）
      const agents: Array<LocalAgent> = defaultAgents(7);

      // ③ 三份固定答案：A 对、B 对、C **错**（110，不是 111）
      const answers: Array<AgentAnswer> = [];
      // **三份固定答案：一份对、两份错（错法不同）。**
      //
      //   A（赢家，能力 0.95）：{"value":175,"items":["w1","w2"]}  —— 数值对、只选了 115
      //   B：{"value":175,"items":["w1","w2","w6"]}                —— 175 = DP 最优，对
      //   C：{"value":175,"items":["w4","w4"]}                     —— 重复选取
      //
      // 赢家错、B 答对 ⇒ B 有资格提异议 ⇒ lock_disputed。
      const a1 = new AgentAnswer();
      a1.agentId = agents[0].agentId;
      a1.text = '{"value":175,"items":["w1","w2"]}';
      answers.push(a1);
      const a2 = new AgentAnswer();
      a2.agentId = agents[1].agentId;
      a2.text = '{"value":175,"items":["w1","w2","w6"]}';
      answers.push(a2);
      const a3 = new AgentAnswer();
      a3.agentId = agents[2].agentId;
      a3.text = '{"value":175,"items":["w4","w4"]}';
      answers.push(a3);

      // ④ 整套协商在设备上跑完
      const out: NegotiationOutcome = negotiate('offline-demo', 7, agents, answers, rule);

      // ⑤ 拼成能读的文本（每一条都来自 out，不是写死的）
      const lines: Array<string> = [];
      lines.push('获胜 Agent：' + out.winner + '（竞价 ' + out.winningBid.toFixed(3) + '）');
      lines.push('端侧判定：' + (out.judged ? '是（规则在设备上跑）' : '否 —— ' + out.judgeNote));
      lines.push('逐条判定：');
      for (let i = 0; i < out.verdicts.length; i++) {
        const v = out.verdicts[i];
        lines.push('  · #' + (i + 1) + '  ' + (v.ok ? 'ok' : v.kind) + '  ' + v.reason);
      }
      lines.push('异议数：' + out.objectionCount + '（阻断权重合计 ' + out.blockingWeight.toFixed(2) + '）');
      for (let i = 0; i < out.evidence.length; i++) {
        const e: EvidenceCertificate = out.evidence[i];
        lines.push('  证书#' + (i + 1) + '：task=' + e.taskId + ' tag=' + e.answerTag
          + ' rule=' + e.ruleId + '@' + e.ruleVersion + ' verdict=' + e.verdict);
        lines.push('          reason=' + e.reason);
      }
      lines.push('决策：' + out.decision + (out.blocked ? '（锁不上 —— 有未解决的阻断异议）' : ''));

      this.offlineText = lines.join('\n');
      this.offlineDecision = out.decision;
    } catch (e) {
      this.offlineText = '离线演示失败：' + (e as Error).message;
      this.offlineDecision = '失败';
    }
  }

  /** 首屏大号数字（视觉验收口径：退后一步也能第一眼抓到） */
  /**
   * 分布式键值存储自检：建库 → 写 → 读回 → 比对。
   *
   * **这是补评审第 7 条「无分布式数据服务」的那一条。**
   * 用 `@kit.ArkData` 的 `distributedKVStore`（不是 SQLite，不是应用沙箱文件）——
   * 它是鸿蒙的**分布式**数据服务，设计上跨设备同步。
   *
   * 单设备也能跑通「建库 / 写 / 读回」这一半，跨设备同步需要两台互信设备
   * （那个条件本环境不满足，见 NATIVE-LAYER 的边界表）。
   *
   * **所以这条自检证明的是「API 真的调通了」，不是「跨设备同步验证过」。**
   * 两者不能混说。
   */
  private async kvSelfTest(): Promise<void> {
    try {
      const cfg: distributedKVStore.KVManagerConfig = {
        context: getContext(this) as common.UIAbilityContext,
        bundleName: 'com.ohcobid.lite.terminal'
      };
      const mgr: distributedKVStore.KVManager = distributedKVStore.createKVManager(cfg);
      const opt: distributedKVStore.Options = {
        createIfMissing: true,
        encrypt: false,
        backup: false,
        autoSync: true,          // 分布式同步开关：单设备时无对端，但开关是真的
        kvStoreType: distributedKVStore.KVStoreType.SINGLE_VERSION,
        securityLevel: distributedKVStore.SecurityLevel.S1
      };
      const store: distributedKVStore.SingleKVStore =
        await mgr.getKVStore('ohcobid_vdr', opt) as distributedKVStore.SingleKVStore;

      const key: string = 'vdr_state';
      const value: string = 'OPEN->VALIDATED';
      await store.put(key, value as string);
      // 不标注类型：get() 的返回不是 Value，让它自己推断，再统一转成字符串比较。
      const backStr: string = String(await store.get(key));

      const ok: boolean = backStr === value;
      this.kvText = `分布式 KV：写 ${key}=${value}，读回 ${backStr} → ${ok ? '一致' : '不一致'}`;
    } catch (e) {
      // 失败也要显示出来 —— 这条自检的价值一部分就在于「它会不会失败」。
      this.kvText = `分布式 KV：调用失败 —— ${(e as Error).message}`;
    }
  }

  /**
   * 探一次真实 LLM 端点的 HTTPS 可达性。
   *
   * **这条不是「在设备侧跑真实模型」** —— 那需要 API key，
   * 而把 key 打进 HAP 是安全事故（HAP 是分发的，反编译就能拿到）。
   * 正确的做法是主机侧代理（本项目本来就是这么做的）。
   *
   * 这条探针回答的是一个更窄的问题：**设备能不能把请求真的发到 LLM 服务商那里。**
   * 能，说明「设备侧直连模型」这条路在网络层是通的，缺的只是密钥与代理架构；
   * 不能，说明连链路都不通，那讨论架构没意义。
   *
   * 用 `GET https://api.deepseek.com`（不带 key）：预期返回 4xx ——
   * **拿到 4xx 就说明 TLS 握手、DNS、出网全通**，只是没凭据。
   */
  private async probeLlmEndpoint(): Promise<void> {
    const req = http.createHttp();
    const t0: number = Date.now();
    try {
      const res = await req.request('https://api.deepseek.com', {
        method: http.RequestMethod.GET,
        expectDataType: http.HttpDataType.STRING,
        connectTimeout: 8000,
        readTimeout: 8000
      });
      const ms: number = Date.now() - t0;
      this.llmNetText = `LLM 端点可达：HTTPS ${res.responseCode}，${ms} ms`
        + `（不带密钥，预期 4xx —— 说明 DNS/TLS/出网全通）`;
    } catch (e) {
      this.llmNetText = `LLM 端点不可达：${(e as Error).message}`;
    } finally {
      req.destroy();
    }
  }

  /*
   * 长驻原生服务端的三个动作。
   *
   * 为什么需要一个「长驻」入口：serverBench 是跑完就停的压测，
   * 没法观察「连接断开之后服务端还在不在」。而**断连恢复**正是稳定性要看的。
   *
   * 端口传 0 表示让系统分配，返回值 > 0 就是实际端口。
   */
  private startLiveServer(): void {
    const port: number = nativeServerStart(0);
    if (port > 0) {
      this.liveServerText = `监听 127.0.0.1:${port}\n`
        + `hdc fport tcp:19999 tcp:${port} 之后可从宿主机连入\n`
        + `发一帧 [4 字节大端长度][UTF-8] 即可收到回显`;
    } else {
      this.liveServerText = '启动失败（原生库不可用？）';
    }
  }

  private stopLiveServer(): void {
    const stats: string = nativeServerStats();
    nativeServerStop();
    this.liveServerText = '已停止\n' + stats;
  }

  private refreshLiveServer(): void {
    this.liveServerText = nativeServerStats();
  }

  @Builder
  headline() {
    Row() {
      Column() {
        Text('24/24').fontSize(26).fontWeight(FontWeight.Bold).fontColor('#0077CC')
        Text('闭包审计 R1–R11').fontSize(11).fontColor('#4E6A82')
      }.layoutWeight(1)
      Column() {
        Text('900').fontSize(26).fontWeight(FontWeight.Bold).fontColor('#0077CC')
        Text('真实模型运行').fontSize(11).fontColor('#4E6A82')
      }.layoutWeight(1)
      Column() {
        Text('1 对 6').fontSize(26).fontWeight(FontWeight.Bold).fontColor('#0077CC')
        Text('同成功率的调用').fontSize(11).fontColor('#4E6A82')
      }.layoutWeight(1)
      Column() {
        Text('170.0 对 1413.4').fontSize(20).fontWeight(FontWeight.Bold).fontColor('#0077CC')
        Text('平均 tokens').fontSize(11).fontColor('#4E6A82')
      }.layoutWeight(1)
    }
    .width('100%')
    .padding(14)
    .margin({ top: 10 })
    .backgroundColor('#FFFFFF')
    .borderRadius(12)
    .border({ width: 2, color: '#B8E3FF' })
  }

  // 与 card() 同一个道理：参数必须传对象。
  // 这里原来写的是 `bars(title: string, rows: string[][])`，而 rows 来自
  // `@State costRows` —— 值参数同样是快照，状态变了不会重绘。
  @Builder
  bars(params: BarsParams) {
    Column() {
      Text(params.title).fontSize(14).fontColor('#12304A').fontWeight(FontWeight.Bold).width('100%')
      ForEach(params.rows, (r: string[]) => {
        Row() {
          Text(r[0]).fontSize(12).fontColor('#334E68').width(150)
          Text(r[1]).fontSize(12).fontColor('#0077CC').fontWeight(FontWeight.Bold).width(70)
          Row().height(14).width(Math.min(280, Number(r[2]) * 0.05 + 6)).backgroundColor('#0077CC').borderRadius(7)
        }.width('100%').margin({ top: 6 })
      }, (r: string[]) => r[0])
    }
    .padding(14).margin({ top: 10 }).width('100%')
    .alignItems(HorizontalAlign.Start)
    .backgroundColor('#FFFFFF').borderRadius(12).border({ width: 1, color: '#B8E3FF' })
  }

  // ⚠️ 参数必须**传对象**，不能是两个裸字符串。
  //
  // 2026-10-26 定位到的真 bug：`card(title: string, body: string)` 这种**值参数**写法，
  // 父组件 @State 变了也不会重新执行 builder —— 于是 refresh() 里
  // `this.status = '已连接 · 469 字节'`（console 日志 B8 亲眼看到字段变了）
  // 而界面一直停在初始值「未连接」。gemini 第 3 条报的就是这个现象。
  //
  // 验证方式：把「状态」那一行从 card() 改成内联 `Text(this.status)`，一按 Enter 就成了
  // 「已连接 · 469 字节」。改回 card() 又不动。
  //
  // 修法：改成传一个对象，ArkUI 才会在渲染时追踪它内部的属性访问。
  @Builder
  card(params: CardParams) {
    Column() {
      Text(params.title).fontSize(14).fontColor('#12304A').fontWeight(FontWeight.Bold).width('100%')
      Text(params.body.length > 0 ? params.body : '—')
        .fontSize(13).fontColor('#334E68').width('100%').margin({ top: 6 })
    }
    .padding(14)
    .margin({ top: 10 })
    .width('100%')
    .alignItems(HorizontalAlign.Start)
    .backgroundColor('#FFFFFF')
    .borderRadius(12)
    .border({ width: 1, color: '#B8E3FF' })
  }


  // 键盘与点击共用的动作（2026-10-26）。
  // 抽成方法是为了让 onClick 和 onKeyEvent 调同一个入口 —— 两边各写一份迟早会写岔。
  private askRunOnce(): void {
    AlertDialog.show({
      title: '发起一次协商',
      message: '将在主机侧执行一次离线协商演示（零模型调用），并写入服务端审计。',
      primaryButton: { value: '取消', action: () => {} },
      secondaryButton: { value: '确认发起', action: () => { this.runOnce(); } }
    });
  }

  private gotoDemo(): void {
    router.pushUrl({ url: 'pages/DistributedDemo' }).catch((e: Error) => {
      this.status = '跳转失败：' + e.message;
    });
  }

  private loadOfflineBoth(): void {
    const ctx = getContext(this) as common.UIAbilityContext;
    this.loadOffline(ctx);
    this.loadOfflineData(ctx);
  }

  build() {
    Column() {
      Text('OH-CoBid-Lite · 交互终端').fontSize(20).fontWeight(FontWeight.Bold).fontColor('#12304A')
        .width('100%')
      Text('协商与实验运行在主机侧；本终端只做交互与展示')
        .fontSize(12).fontColor('#4E6A82').width('100%').margin({ top: 4 })

      this.headline()

      Row() {
        TextInput({ text: this.host, placeholder: '主机局域网 IP' })
          .layoutWeight(3).fontSize(14).height(40)
          .onChange((v: string) => { this.host = v; })
        TextInput({ text: this.port, placeholder: '端口' })
          .layoutWeight(1).fontSize(14).height(40).margin({ left: 8 })
          .onChange((v: string) => { this.port = v; })
        // 键盘可达性（2026-10-26 加）。
        //
        // 为什么加：这台模拟器上**触摸注入完全不可用** —— 用系统弹窗的「知道了」做过
        // 对照（`uinput -T -c` 与 `uitest uiInput click` 都点不动，`uinput -K` 键盘一次就关掉），
        // MatePad Pro 13 与 Mate X7 两台都一样。于是这个界面在自动化下**根本没法被操作**。
        //
        // 而键盘可达性本身就该有：用外接键盘 / 无障碍辅助时，按钮必须能被 Tab、
        // 方向键选中并按 Enter 触发。缺了它不是「不方便」，是「用不了」。
        //
        // 所以这里给「连接」按钮显式 focusable + 首次默认焦点 + onKeyEvent（Enter / 空格）。
        // 视觉上没有任何变化。
        Button(this.loading ? '…' : '连接')
          .fontSize(14).height(40).width(96).margin({ left: 8 })
          .focusable(true)
          .defaultFocus(true)
          .onClick(() => { this.refresh(); })
          .onKeyEvent((event: KeyEvent) => {
            if (event.type !== KeyType.Down) {
              return;
            }
            const code: number = event.keyCode;
            // 2054 = KEYCODE_ENTER，2050 = KEYCODE_SPACE
            if (code === 2054 || code === 2050) {
              this.refresh();
            }
          })
      }.width('100%').margin({ top: 12 })

      Scroll() {
        Column() {
      // **离线现场演示：装得上、断网能用**（外部评审 W1）
      // 放在最前面 —— 它不需要主机，评委装完就能点。
      Column() {
        Text('离线现场演示（不联网、不接主机）')
          .fontSize(14).fontColor('#12304A').fontWeight(FontWeight.Bold).width('100%')
        Text('没有网络、没有 API、没有标准答案。设备自己用 DP 重算，抓出两份错答案，拒绝锁定。')
          .fontSize(11).fontColor('#4E6A82').width('100%').margin({ top: 4 })
        Button('在设备上跑一次完整协商')
          .fontSize(14).width('100%').height(42).margin({ top: 8 })
          .onClick(() => { this.runOfflineNegotiation(); })
        Text('决策：' + this.offlineDecision)
          .fontSize(14).fontWeight(FontWeight.Bold).margin({ top: 8 })
          .fontColor(this.offlineDecision === 'lock' ? '#1B7F3B' : '#B4232B')
        if (this.offlineText.length > 0) {
          Text(this.offlineText)
            .fontSize(12).fontColor('#334E68').width('100%').margin({ top: 6 })
        }
      }
      .width('100%').padding(14).margin({ top: 6, bottom: 6 })
      .backgroundColor('#F5FAFF').borderRadius(10)
      .border({ width: 1, color: '#D6E8F7' })


          this.card({ title: '状态', body: this.status })
          this.card({ title: '原生层（NAPI / C）', body: this.nativeText })
          this.card({ title: '原生 TCP 服务端', body: this.serverText })
          this.card({ title: '原生 VDR 状态机', body: this.vdrText })
          this.card({ title: '原生并发压测', body: this.benchText })
          this.card({ title: '产品路径分帧', body: this.frameText })
          this.card({ title: '分布式数据服务（ArkData）', body: this.kvText })
          this.card({ title: 'LLM 端点连通性（网络层）', body: this.llmNetText })
          Column() {
            Text('长驻原生 TCP 服务端').fontSize(19).fontWeight(FontWeight.Bold).margin({ bottom: 8 })
            Text(this.liveServerText).fontSize(13).width('100%')
            Row({ space: 8 }) {
              Button('启动服务端').fontSize(14).onClick(() => this.startLiveServer())
              Button('刷新统计').fontSize(14).onClick(() => this.refreshLiveServer())
              Button('停止').fontSize(14).onClick(() => this.stopLiveServer())
            }.margin({ top: 10 })
          }
          .width('100%').padding(16).margin({ bottom: 12 })
          .backgroundColor('#16232b').borderRadius(12)
          this.card({ title: 'Transport / 指标', body: this.overviewText })
          this.card({ title: 'Agent 拓扑', body: this.agentsText })
          this.card({ title: 'Consensus / Lock', body: this.consensusText })
          // 键盘可达性（2026-10-26）：这五个按钮都加 focusable + onKeyEvent。
          //
          // 两个理由，都很实在：
          // 1. **无障碍**：外接键盘或辅助功能下，按钮必须能被选中并按 Enter/空格触发。
          //    原来只有 onClick，键盘用户用不了这个界面。
          // 2. **可测**：这台模拟器的触摸注入完全不可用（用系统弹窗做过对照，
          //    uinput -T -c 与 uitest uiInput click 都点不动，uinput -K 键盘有效）。
          //    加了之后，任何按钮都能用 keyEvent 驱动，包括「离线演示」——
          //    那个按钮填的是 @State costRows，是 bars() 的数据源。
          Row() {
            Button('刷新').fontSize(14)
              .focusable(true)
              .onClick(() => { this.refresh(); })
              .onKeyEvent((event: KeyEvent) => {
                if (event.type === KeyType.Down && (event.keyCode === 2054 || event.keyCode === 2050)) {
                  this.refresh();
                }
              })
            Button('发起协商').fontSize(14).margin({ left: 10 })
              .focusable(true)
              .onClick(() => { this.askRunOnce(); })
              .onKeyEvent((event: KeyEvent) => {
                if (event.type === KeyType.Down && (event.keyCode === 2054 || event.keyCode === 2050)) {
                  this.askRunOnce();
                }
              })
            Button('离线演示').fontSize(14).margin({ left: 10 })
              .focusable(true)
              .onClick(() => { this.loadOfflineBoth(); })
              .onKeyEvent((event: KeyEvent) => {
                if (event.type === KeyType.Down && (event.keyCode === 2054 || event.keyCode === 2050)) {
                  this.loadOfflineBoth();
                }
              })
            Button('访问留证').fontSize(14).margin({ left: 10 })
              .focusable(true)
              .onClick(() => { this.loadAccess(); })
              .onKeyEvent((event: KeyEvent) => {
                if (event.type === KeyType.Down && (event.keyCode === 2054 || event.keyCode === 2050)) {
                  this.loadAccess();
                }
              })
            // 端侧分布式演示页：直接在设备上跑 @ohcobid/framework 的软总线网关收发帧。
            // 该页已在 main_pages.json 注册；这里只做跳转入口。未在双机环境验证，页面内会明示。
            Button('端侧分布式').fontSize(14).margin({ left: 10 })
              .focusable(true)
              .onClick(() => { this.gotoDemo(); })
              .onKeyEvent((event: KeyEvent) => {
                if (event.type === KeyType.Down && (event.keyCode === 2054 || event.keyCode === 2050)) {
                  this.gotoDemo();
                }
              })
          }.width('100%').margin({ top: 12 })
          this.card({ title: '服务端访问记录（取证）', body: this.accessText })
          if (this.costRows.length > 0) {
            this.bars({ title: '方法对比（随包快照 · phase2A 管线复现轮，非效果对照）：调用次数 / 平均 tokens', rows: this.costRows })
          }
          if (this.taskLine.length > 0) { this.card({ title: '任务清单', body: this.taskLine }) }
          Text('口径：UA/访问记录只能证明该终端访问过控制台，不能作为 Agent 在该设备上运行的证据。')
            .fontSize(11).fontColor('#4E6A82').width('100%').margin({ top: 12, bottom: 20 })
        }.width('100%')
      }.layoutWeight(1).width('100%').margin({ top: 6 })
    }
    .width('100%').height('100%').padding(16).backgroundColor('#F9FFFF')
  }
}

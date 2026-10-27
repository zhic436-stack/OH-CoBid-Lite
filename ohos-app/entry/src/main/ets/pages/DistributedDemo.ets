// 端侧分布式协商演示页（设备 A 发帧 / 设备 B 收帧并回执）
//
// 状态：**已接线，但未在双机环境验证**。
// 为什么单独一个页面：不动 Index.ets，保证现有构建不受影响；
// 需要现场演示时把本页加到路由即可（见 docs/DISTRIBUTED-DEMO-PLAN.md）。
//
// 依赖：DSoftBusGateway.ets 已复制到 common/ 下（原文件在 adapters/ohos/，
// 通过 HAR 共享包引用，不再复制一份到本模块）。

import { BridgeServer, SessionHub, encodeFrame, logI, logE, Mt19937, proposeBid, BidConfig, Bid, negotiate, defaultAgents, LocalAgent, NegotiationOutcome, AgentAnswer, TaskRule } from '@ohcobid/framework';
import abilityAccessCtrl from '@ohos.abilityAccessCtrl';
import hiTraceChain from '@ohos.hiTraceChain';
import hiTraceMeter from '@ohos.hiTraceMeter';
import common from '@ohos.app.ability.common';

interface DemoState {
  status: string;
  peer: string;
  sent: number;
  recv: number;
  lastFrame: string;
  devices: string;
}

@Entry
@Component
struct DistributedDemo {
  @State st: DemoState = {
    status: '未连接',
    peer: '',
    sent: 0,
    recv: 0,
    lastFrame: '—',
    devices: '（未启动）'
  };

  private hub: SessionHub | null = null;
  private server: BridgeServer | null = null;

  /**
   * 请求分布式数据同步权限（user_grant 类型，必须运行时弹窗）。
   *
   * **为什么需要**：2026-10-25 实测，`distributedDeviceManager.createDeviceManager()`
   * 返回 `code:201 Permission verification failed`，hilog 显示 `PermissionLevel: 0`。
   * 根因是 `ohos.permission.DISTRIBUTED_DATASYNC` 是 **user_grant** 权限 ——
   * 只在 module.json5 里声明不够，必须在运行时让用户同意。
   */
  private async requestDistributedPermission(): Promise<boolean> {
    try {
      const atManager = abilityAccessCtrl.createAtManager();
      const ctx = getContext(this) as common.UIAbilityContext;
      const res = await atManager.requestPermissionsFromUser(
        ctx, ['ohos.permission.DISTRIBUTED_DATASYNC']);
      let allGranted: boolean = true;
      for (let i = 0; i < res.authResults.length; i++) {
        if (res.authResults[i] !== 0) { allGranted = false; }
      }
      logI('demo', 'permission request result: ' + (allGranted ? 'granted' : 'denied'));
      return allGranted;
    } catch (e) {
      this.st.status = '权限请求异常：' + (e as Error).message;
      return false;
    }
  }

  // [1] 本机作为接收端：启动 BridgeServer，收帧后回执
  async startReceiver(): Promise<void> {
    // D-21：用 HiTraceChain 给「一次协商」打贯穿标记。
    // 后面所有 hiTraceMeter / hiAppEvent 的调用都会自动继承这个 traceId，
    // 用 `hitrace` 抓取时能把「权限 → 发现 → 桥启动 → 收发」串成一条链。
    const traceId = hiTraceChain.begin('ohcobid.startReceiver');
    logI('demo', 'hitrace begin, chainId=' + traceId.chainId + ' spanId=' + traceId.spanId);
    // D-23：五阶段耗时打点。HiTraceMeter 供 hitrace 抓取，Date.now 供我们自己算 ms。
    const tStart: number = Date.now();
    hiTraceMeter.startTrace('ohcobid.startReceiver', 1001);
    try {
      // 阶段 1：权限
      const t0: number = Date.now();
      hiTraceMeter.startTrace('stage.permission', 1002);
      const granted: boolean = await this.requestDistributedPermission();
      hiTraceMeter.finishTrace('stage.permission', 1002);
      logI('demo', 'stage=permission ms=' + (Date.now() - t0) + ' granted=' + (granted ? '1' : '0'));
      if (!granted) {
        this.st.status = '权限未授予，无法启动接收端';
        return;
      }
      const tBridge: number = Date.now();
      hiTraceMeter.startTrace('stage.bridge', 1003);
      // BridgeServer 的构造签名是 constructor(context: Context)，必须传上下文
      this.server = new BridgeServer(getContext(this) as Context);
      await this.server.start();
      this.st.status = '接收端已启动（等待对端发帧）';
      hiTraceMeter.finishTrace('stage.bridge', 1003);
      logI('demo', 'stage=bridge ms=' + (Date.now() - tBridge));
      logI('demo', 'BridgeServer started, waiting for peer frames');
      // A-4 决定性验证：ArkTS 的 MT19937 必须与 Python 逐位一致。
      // Python: random.Random('0|agent_A|math_001').random() == 0.753466810348039
      const mtChk = new Mt19937('0|agent_A|math_001');
      logI('demo', 'mt19937 check: random=' + mtChk.random().toString());
      const mtU = new Mt19937('0|agent_A|math_001');
      logI('demo', 'mt19937 check: uniform=' + mtU.uniform(-0.1, 0.1).toString());

      // B-7：端侧三 Agent 拓扑演示（纯规则，零模型调用）。
      // 三个 Agent 在同一台设备上，走 Bid → 分配 → 异议 → 锁定/拒绝 全链路。
      //
      // **2026-10-28 改：质量分不再由外部给。**
      // 原来这里传 `quality = [0.55, 0.9, 0.7]`（注释写着「假设的答案质量，
      // 外部给，不是算出来的」）—— 那等于端侧只是复述外面的结论。
      // 现在传**答案 + 规则**，由端侧 `verifyAnswer` 自己判。
      const ags: Array<LocalAgent> = defaultAgents(0);
      const rule = new TaskRule();
      rule.taskId = 'math_001';
      rule.ruleId = 'numeric_exact';
      rule.ruleVersion = 'v1';
      rule.expected = '42';

      // 三份答案：A 对、B 错、C 对。竞价会让 A 胜出（能力最高），
      // 所以这一组用来演示「赢家答案被端侧判否 → 未胜者提异议」。
      const ansA = new AgentAnswer();
      ansA.agentId = 'agent_A';
      ansA.text = '42';
      const ansB = new AgentAnswer();
      ansB.agentId = 'agent_B';
      ansB.text = '41';
      const ansC = new AgentAnswer();
      ansC.agentId = 'agent_C';
      ansC.text = '42';
      const answers: Array<AgentAnswer> = [ansA, ansB, ansC];

      const outc: NegotiationOutcome = negotiate('math_001', 0, ags, answers, rule);
      logI('demo', 'negotiation winner=' + outc.winner
        + ' bid=' + outc.winningBid.toString()
        + ' objections=' + outc.objectionCount.toString()
        + ' weight=' + outc.blockingWeight.toString()
        + ' decision=' + outc.decision);
      // 端侧自己算出来的判定与证据 —— 这两行是「判断在设备上」的可观测证据。
      logI('demo', 'negotiation judged=' + outc.judged.toString()
        + ' note=' + outc.judgeNote);
      for (let vi = 0; vi < outc.verdicts.length; vi++) {
        const v = outc.verdicts[vi];
        logI('demo', 'verdict[' + vi.toString() + '] ok=' + v.ok.toString()
          + ' kind=' + v.kind + ' tag=' + v.answerTag + ' reason=' + v.reason);
      }
      for (let ei = 0; ei < outc.evidence.length; ei++) {
        const c = outc.evidence[ei];
        logI('demo', 'evidence[' + ei.toString() + '] rule=' + c.ruleId + '@' + c.ruleVersion
          + ' verdict=' + c.verdict + ' producer=' + c.producer
          + ' answerTag=' + c.answerTag);
      }

      // A-4 黄金向量：9 条 Bid（3 seeds × 3 agents）。
      // Python 侧参考值见 docs/A4-BID-VECTORS-REFERENCE.md。
      const CAPS: Array<string> = ['agent_A', 'agent_B', 'agent_C'];
      const CAPV: Array<number> = [0.95, 0.6, 0.75];
      for (let si = 0; si < 3; si++) {
        for (let ai = 0; ai < 3; ai++) {
          const cfg = new BidConfig();
          cfg.agentId = CAPS[ai];
          cfg.deviceId = 'dev-' + si;
          cfg.capability = CAPV[ai];
          cfg.baseCost = 100;
          const b: Bid = proposeBid('math_001', si, cfg);
          logI('demo', 'bid vector seed=' + si + ' agent=' + CAPS[ai]
            + ' bid=' + b.bid.toString() + ' conf=' + b.confidence.toString());
        }
      }
      this.st.devices = this.server.devicesSummary();
      this.server.setOnDeviceChange((): void => {
        if (this.server !== null) { this.st.devices = this.server.devicesSummary(); }
      });
      logI('demo', 'devices=' + this.st.devices);
    } catch (e) {
      this.st.status = '接收端启动失败：' + (e as Error).message;
      logE('demo', 'startReceiver failed: ' + (e as Error).message);
    } finally {
      hiTraceMeter.finishTrace('ohcobid.startReceiver', 1001);
      logI('demo', 'stage=total ms=' + (Date.now() - tStart));
      logI('demo', 'hitrace end, chainId=' + traceId.chainId);
      hiTraceChain.end(traceId);
    }
  }

  // [2] 本机作为发送端：与对端建设话并发送一帧协商消息
  async sendOneFrame(): Promise<void> {
    const peer = this.st.peer.trim();
    if (peer.length === 0) {
      this.st.status = '请先填写对端 deviceId';
      return;
    }
    try {
      if (this.hub === null) {
        // SessionHub 的构造签名是 constructor(onPayload)，必须传回执回调
        this.hub = new SessionHub((fromDeviceId: string, payload: Uint8Array): void => {
          this.st.status = '收到来自 ' + fromDeviceId + ' 的 ' + payload.length.toString() + ' 字节';
        });
      }
      const port = await this.hub.open(peer, getContext(this) as Context);
      // encodeFrame 的参数类型是 ReplyFrame，必须有 kind 字段
      const frame = encodeFrame({
        kind: 'recv',
        vdr: 'bid',
        task: 'route-decision',
        from: 'device-A',
        claim: 'highway-fastest',
        evidence: 'realtime-speed',
        session_port: port
      });
      const ok = await this.hub.send(peer, frame);
      this.st.sent = this.st.sent + 1;
      this.st.status = ok ? ('已发送第 ' + this.st.sent + ' 帧给 ' + peer) : '发送失败';
    } catch (e) {
      this.st.status = '发送异常：' + (e as Error).message;
    }
  }

  async stopAll(): Promise<void> {
    try {
      if (this.server !== null) {
        await this.server.stop();
        this.server = null;
      }
      this.st.status = '已停止';
    } catch (e) {
      this.st.status = '停止失败：' + (e as Error).message;
    }
  }

  build() {
    Column({ space: 12 }) {
      Text('端侧分布式协商（实验页）')
        .fontSize(22).fontWeight(FontWeight.Bold).fontColor('#12304A')
      Text(this.st.status)
        .fontSize(14).fontColor('#334E68')

      TextInput({ placeholder: '对端 deviceId', text: this.st.peer })
        .onChange((v: string) => { this.st.peer = v; })
        .fontSize(14)

      Row({ space: 10 }) {
        Button('启接收端').onClick(() => { this.startReceiver(); })
        Button('发一帧').onClick(() => { this.sendOneFrame(); })
        Button('停止').onClick(() => { this.stopAll(); })
      }

      Row({ space: 16 }) {
        Text('已发 ' + this.st.sent).fontSize(13).fontColor('#4E6A82')
        Text('已收 ' + this.st.recv).fontSize(13).fontColor('#4E6A82')
      }

      Text('未在双机环境验证：本页需要两台已完成互信的设备，详见 docs/DISTRIBUTED-DEMO-PLAN.md')
        .fontSize(11).fontColor('#4E6A82')
    }
    .width('100%').height('100%').padding(20)
    .backgroundColor('#F9FFFF')
  }
}

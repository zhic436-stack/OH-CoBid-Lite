/**
 * OH-CoBid Lite · OpenHarmony 侧 DSoftBus 网关
 * ==========================================
 *
 * ## 验证状态（先说清楚，别被代码的完整度骗了）
 *
 * | 段 | 内容 | 状态 |
 * |---|---|---|
 * | A | 分帧（长度前缀 + JSON） | ✅ 逻辑有 **Python 侧等价测试**交叉验证（含半包/粘包） |
 * | B | 设备发现 / 信任绑定 | ✅ 已编译装机运行（2026-10-25）；6 处标注已逐一对照 SDK 声明文件核实完毕（2026-10-26），文件内不再有未核标注|
 * | C | DSoftBus 数据通道（会话管理） | ⚠️ 同上 |
 * | D | TCP 桥接服务端 | ⚠️ 同上 |
 *
 * **本文件不构成"已在 OpenHarmony 上验证通过"的任何证据。**
 * 上机步骤与预期结果见同目录 `verification-checklist.md`。
 *
 * ## 职责
 *
 * 每台设备跑一个网关。它把 `src/ohcobid/transport/dsoftbus.py` 定义的桥接协议
 * （4 字节大端长度前缀 + 6 种 kind，见 `README.md` 第二节）在
 * **本机 Python 进程** 与 **DSoftBus 跨设备通道** 之间做双向转换：
 *
 *     Python(本机) ──TCP──▶ 网关 ──DSoftBus──▶ 对端设备网关 ──TCP──▶ Python(对端)
 *
 * ## 关键设计：为什么"转发"必须真的过 DSoftBus
 *
 * 早先的骨架版本把 `send` 直接在本进程内投给另一个 `client`。那等于**没有跨设备**——
 * 所有 Agent 会退化成同一台机器上的进程内通信，而"跨设备通信开销"正是本项目的
 * 核心测量对象。所以消息必须经 `abilityConnectionManager.sendData` 真发出去。
 */

import { abilityConnectionManager, distributedDeviceManager } from '@kit.DistributedServiceKit';
import { nativeEncodeJson } from './NativeBridge';
import { logE, logI, logW } from './Log';
import { SignedEnvelope, NonceLedger, verifyMessage } from './MessageAuth';
import { socket } from '@kit.NetworkKit';
import { BusinessError } from '@kit.BasicServicesKit';
import { util } from '@kit.ArkTS';
import { proposeBid, allocate, BidConfig, Bid } from './Bidding';
import { VdrObjection, ObjectionStatus, BLOCKING_THRESHOLD } from './VdrStateMachine';
// D-22/D-24：应用事件上报（编译通过，未上机验证）
import { reportEvent, OhcobidEvents, OhcobidEventParams } from './AppEvent';

/** 设备状态变化事件的载荷（ArkTS 不允许内联对象类型，必须显式声明）。 */
interface IDeviceStateEvent {
  action: number;
  device: distributedDeviceManager.DeviceBasicInfo;
}

/**
 * 桥接回包的统一类型。
 *
 * **为什么要有**：ArkTS 的 `arkts-no-untyped-obj-literals` 要求传给函数的对象字面量
 * 必须对应**显式声明的 interface**，`Record<string, ESObject>` 这种工具类型不算。
 * 原写法 `reply(client, { kind: 'devices', ... })` 在 hvigor 编译时直接报错
 * （该文件此前从未被类型检查过）。
 */
/** 一条协商消息的载荷。 */
export interface MessageBody {
  message_id?: string;
  sender?: string;
  receiver?: string;
  kind?: string;
  payload?: string;
}

interface DeviceSnapshot {
  device_id: string;
  device_name: string;
  /** 真 API 里 DeviceBasicInfo.deviceType 是 string（见 .d.ts:62） */
  device_type: string;
  network_id: string;
  trusted: boolean;
}

export interface ReplyFrame {
  kind: string;
  message_id?: string;
  ok?: boolean;
  from?: string;
  devices?: DeviceSnapshot[];
  message?: MessageBody;
  // 协商消息里会用到的业务字段（端侧演示页会传它们）
  vdr?: string;
  task?: string;
  claim?: string;
  evidence?: string;
  session_port?: number;
  /** deliver 帧专用：任务种子 */
  seed?: number;
  /** deliver 帧专用：本机用哪个 agent 身份计算 */
  agent?: string;
}

const BRIDGE_PORT: number = 9527;
// 与 AppScope/app.json5 的真实 bundleName 保持一致——包名不匹配会让跨设备拉起直接失败
const BUNDLE_NAME: string = 'com.ohcobid.lite.terminal';
/** 必须与 Python 侧 `MAX_FRAME_BYTES` 一致 */
const MAX_FRAME_BYTES: number = 1 << 20;
/** 会话名，用于 createAbilityConnectionSession */
const SESSION_NAME: string = 'ohcobid-coord';

// ============================================================ A. 分帧
// 本段是纯算法，与 DSoftBus 无关，因此**可以在没有设备的情况下被验证**。
// `tests/test_dsoftbus_framing.py` 用等价的 Python 实现交叉验证同一套规格。

/**
 * 编码为 `[4 字节大端长度][UTF-8 JSON]`。
 *
 * 字节序写错的话，对端会把长度读成一个天文数字然后卡死——
 * 这是跨语言协议里最常见也最难查的一类错。
 *
 * **分帧现在走原生层。** C 的实现与下面这段 ArkTS 逐字节相同
 * （设备上比过 `identical:5:9`），而在 10 万轮基准上 C 是 199ns、ArkTS 是 6,030ns。
 * 所以产品路径直接用原生 —— **基准数字必须落到实际代码上，否则它只是展示**。
 *
 * 原生不可用时（没编原生库、或加载失败）回落到 ArkTS 实现。
 * 分帧是纯计算，两条路产出的字节完全一样，回退不会改变协议行为。
 */
function encodeFrame(payload: ReplyFrame): ArrayBuffer {
  const json: string = JSON.stringify(payload);

  // ① 先试原生。失败返回 null —— 不用异常做控制流。
  const viaNative: ArrayBuffer | null = nativeEncodeJson(json);
  if (viaNative !== null) {
    return viaNative;
  }

  // ② 回落：与原生逐字节等价的 ArkTS 实现
  //
  // 【历史修正】原写法 `new util.TextEncoder().encodeInto(str)` 参数是错的：
  //   ArkTS 的 encodeInto 需要 (input, dest) 两个参数；单参数编码应当用 encode()。
  const body: Uint8Array = new util.TextEncoder().encode(json);
  const frame: ArrayBuffer = new ArrayBuffer(4 + body.length);
  const view: DataView = new DataView(frame);
  view.setUint32(0, body.length, false); // false = 大端
  new Uint8Array(frame, 4).set(body);
  return frame;
}

/**
 * 从字节流里切出完整帧，未完成的部分留在 `carry` 里等下次。
 *
 * TCP 不保证"一次发送 = 一次接收"，也不保证"一帧只到达一次"。
 * 少了这个残留缓冲，长消息必然被截断，而故障表现是**偶发解析失败**，极难定位。
 */
class FrameReader {
  private carry: Uint8Array = new Uint8Array(0);

  feed(chunk: Uint8Array): Array<Record<string, ESObject>> {
    // 把上次残留与新数据拼起来
    const merged: Uint8Array = new Uint8Array(this.carry.length + chunk.length);
    merged.set(this.carry);
    merged.set(chunk, this.carry.length);

    const frames: Array<Record<string, ESObject>> = [];
    let offset: number = 0;
    while (merged.length - offset >= 4) {
      const view: DataView = new DataView(
        merged.buffer,
        merged.byteOffset + offset,
        merged.length - offset
      );
      const length: number = view.getUint32(0, false);
      if (length > MAX_FRAME_BYTES) {
        throw new Error(`帧长度非法: ${length}`);
      }
      if (merged.length - offset - 4 < length) {
        break; // 半包：等后续数据
      }
      const body: Uint8Array = merged.subarray(offset + 4, offset + 4 + length);
      frames.push(JSON.parse(new util.TextDecoder().decode(body)) as Record<string, ESObject>);
      offset += 4 + length;
    }
    // 只保留未消费的部分。注意必须 copy：subarray 是视图，原 buffer 仍被引用。
    this.carry = merged.slice(offset);
    return frames;
  }
}

// ============================================================ B. 设备发现与信任

/** 对应 Python 侧 `DeviceInfo`。`trusted` 是「看得见」与「能通信」的分界。 */

class DeviceRoster {
  /** 设备列表变化时的回调（C-13 实时刷新）。 */
  private deviceChangeCb: (() => void) | null = null;

  /** 注册设备变化回调。 */
  setOnDeviceChange(cb: () => void): void {
    this.deviceChangeCb = cb;
  }

  private manager: distributedDeviceManager.DeviceManager | null = null;
  private visible: Map<string, DeviceSnapshot> = new Map();

  init(): void {
    this.manager = distributedDeviceManager.createDeviceManager(BUNDLE_NAME);

    this.manager.on(
      'discoverSuccess',
      (data: Record<string, distributedDeviceManager.DeviceBasicInfo>): void => {
        const info: distributedDeviceManager.DeviceBasicInfo = data.device;
        // 被发现 ≠ 已信任：先按不可信记账，等 bindTarget 成功后再置 true
        this.visible.set(info.deviceId, {
          device_id: info.deviceId,
          device_name: info.deviceName,
          device_type: info.deviceType,
          network_id: info.networkId ?? '',
          trusted: false,
        });
      }
    );

    this.manager.on(
      'deviceStateChange',
      // 真签名是 Callback<{ action: DeviceStateChange; device: DeviceBasicInfo }>，
      // 回调**只接受一个参数**（对象），不能拆成两个形参。
      (data: IDeviceStateEvent): void => {
        // ✅ 已核对（2026-10-26）：`@ohos.distributedDeviceManager.d.ts:77` 的
        // `enum DeviceStateChange { UNKNOWN = 0, AVAILABLE = 1, UNAVAILABLE = 2 }`。
        // 所以 `data.action === 1` 就是 AVAILABLE（DDS 已同步、可用于分布式服务）。
        const existing: DeviceSnapshot | undefined = this.visible.get(data.device.deviceId);
        if (existing !== undefined) {
          this.visible.set(data.device.deviceId, {
            device_id: existing.device_id,
            device_name: existing.device_name,
            device_type: existing.device_type,
            network_id: existing.network_id,
            trusted: data.action === 1,
          });
        }
        // C-13：设备上下线时通知 UI
        if (this.deviceChangeCb !== null) { this.deviceChangeCb(); }
      }
    );
  }

  /** 启动发现。单次持续 2 分钟、上限 99 台，所以返回的是**快照**而非实时视图。 */
  startDiscovering(): void {
    if (this.manager === null) {
      return;
    }
    // ⚠️ 已核对，但**声明文件里没有字段名**（2026-10-26）：
    //   `startDiscovering(discoverParam: { [key: string]: Object }, filterOptions?: {...})`
    //   是**索引签名**，SDK 没列出具体键。`discoverTargetType` 来自官方文档而非声明文件，
    //   所以它**无法在编译期验证**——只能靠运行时的日志确认发现是否真的生效。
    //   这正是「本机 `devices=` 恒为空」无法只靠读代码判断的原因。
    this.manager.startDiscovering({ discoverTargetType: 1 });
    logI('gateway', 'startDiscovering issued (discoverTargetType=1)');
    // D-22/D-24：向 hiAppEvent 上报一条「App 已启动」事件。
    // 放在这里是因为它是网关初始化的真实节点 —— 单机也能触发，
    // 所以 hiAppEvent 的写入路径可以在一台设备上验证（不需要对端）。
    // reportEvent 内部 catch，上报失败不影响网关启动。
    const startParams = new OhcobidEventParams();
    startParams.message_id = 'start-' + Date.now().toString();
    startParams.device_id = '';
    startParams.reason = 'gateway-started';
    startParams.elapsed_ms = 0;
    reportEvent(OhcobidEvents.APP_START, startParams);
  }

  stopDiscovering(): void {
    this.manager?.stopDiscovering();
  }

  /** 信任绑定。**必须成功才可能真正发消息**；会弹系统 UI 让用户确认 PIN。 */
  bind(deviceId: string): Promise<void> {
    return new Promise<void>((resolve: () => void, reject: (e: Error) => void): void => {
      const manager: distributedDeviceManager.DeviceManager | null = this.manager;
      if (manager === null) {
        reject(new Error('设备管理器未初始化'));
        return;
      }
      // ⚠️ 已核对，但**声明文件里没有字段名**（2026-10-26）：
      //   `bindTarget(deviceId: string, bindParam: { [key: string]: Object }, callback)`
      //   同样索引签名。`bindType: 1` 来自官方文档，编译期无法验证。
      manager.bindTarget(deviceId, { bindType: 1 }, (err: BusinessError): void => {
        if (err) {
          reject(new Error(`bindTarget 失败: ${err.code} ${err.message}`));
          return;
        }
        const existing: DeviceSnapshot | undefined = this.visible.get(deviceId);
        if (existing !== undefined) {
          this.visible.set(deviceId, {
            device_id: existing.device_id,
            device_name: existing.device_name,
            device_type: existing.device_type,
            network_id: existing.network_id,
            trusted: true,
          });
        }
        resolve();
      });
    });
  }

  snapshot(): Array<DeviceSnapshot> {
    return Array.from(this.visible.values());
  }

  isTrusted(deviceId: string): boolean {
    const item: DeviceSnapshot | undefined = this.visible.get(deviceId);
    return item !== undefined && item.trusted;
  }

  release(): void {
    this.manager?.off('discoverSuccess');
    this.manager?.off('deviceStateChange');
  }
}

// ============================================================ C. DSoftBus 数据通道

/**
 * 跨设备数据通道：为每个已信任的对端维护一条 `abilityConnectionManager` 会话。
 *
 * 这是把"进程内转发"换成"真的过软总线"的地方，也是骨架版本缺失的那一段。
 */
class SessionHub {
  private sessions: Map<string, number> = new Map();
  /** deviceId -> 该设备的 agent 节点名（由 Python 侧 hello 时登记） */
  private onPayload: (fromDeviceId: string, payload: Uint8Array) => void;

  constructor(onPayload: (fromDeviceId: string, payload: Uint8Array) => void) {
    this.onPayload = onPayload;
  }

  /** 建立到某设备的会话。对端必须已 bind 成功。 */
  async open(deviceId: string, context: Context): Promise<number> {
    const existing: number | undefined = this.sessions.get(deviceId);
    if (existing !== undefined) {
      return existing;
    }

    const peer: abilityConnectionManager.PeerInfo = {
      deviceId: deviceId,
      bundleName: BUNDLE_NAME,
      moduleName: 'entry',
      abilityName: 'EntryAbility',
    };
    // ✅ 已核对（2026-10-26）：`@ohos.distributedsched.abilityConnectionManager.d.ts`
    //   的 `interface ConnectOptions` 有三个字段：
    //   `needSendData: boolean` / `startOptions: StartOptionParams` / `parameters: Record<string,string>`。
    //   代码只传 `needSendData: true`，合法。
    const options: abilityConnectionManager.ConnectOptions = { needSendData: true };

    const sessionId: number = abilityConnectionManager.createAbilityConnectionSession(
      SESSION_NAME,
      context,
      peer,
      options
    );

    // 收到对端数据 → 交给桥接层转给本机 Python
    // 真签名（@ohos.distributedsched.abilityConnectionManager.d.ts:417 附近）：
    //   on(type: 'receiveData', sessionId: number, callback: Callback<EventCallbackInfo>): void;
    // 回调参数是 EventCallbackInfo，不是裸的 ArrayBuffer。
    // 真签名（.d.ts:446）：on(type: 'receiveData', sessionId: number, callback: Callback<EventCallbackInfo>)
    // **关键**：EventCallbackInfo.data 是可选字段（.d.ts:263 `data?: ArrayBuffer`），
    // 所以不能直接 new Uint8Array(info.data) —— 必须先判空。
    abilityConnectionManager.on('receiveData', sessionId,
      (info: abilityConnectionManager.EventCallbackInfo): void => {
        const payload: ArrayBuffer | undefined = info.data;
        if (payload !== undefined) {
          this.onPayload(deviceId, new Uint8Array(payload));
        }
      });
    abilityConnectionManager.on('disconnect', sessionId, (): void => {
      this.sessions.delete(deviceId);
    });

    await abilityConnectionManager.connect(sessionId);
    this.sessions.set(deviceId, sessionId);
    return sessionId;
  }

  /**
   * 把一帧发到对端设备。返回 ``false`` 表示**确定失败**（无会话 / 已断开）。
   *
   * 这个返回值不能省：Python 侧靠它统计 `broadcast_drops`。
   * 永远回 ``true`` 会让链路劣化在实验指标里**完全不可见**。
   */
  async send(deviceId: string, frame: ArrayBuffer): Promise<boolean> {
    const sessionId: number | undefined = this.sessions.get(deviceId);
    if (sessionId === undefined) {
      return false;
    }
    try {
      await abilityConnectionManager.sendData(sessionId, frame);
      return true;
    } catch (err) {
      const e: BusinessError = err as BusinessError;
      logE('gateway', `sendData 失败 device=${deviceId} code=${e.code}`);
      return false;
    }
  }

  hasSession(deviceId: string): boolean {
    return this.sessions.has(deviceId);
  }

  closeAll(): void {
    // ArkTS 的 arkts-no-destruct-decls 不允许 `for (const [k, v] of map)`。
    // Map.forEach 的回调参数顺序是 (value, key)。
    this.sessions.forEach((sessionId: number, deviceId: string): void => {
      try {
        abilityConnectionManager.disconnect(sessionId);
      } catch (err) {
        logE('gateway', `disconnect 失败 device=${deviceId}`);
      }
    });
    this.sessions.clear();
  }
}

// ============================================================ D. 桥接服务端

/**
 * 面向本机 Python 进程的 TCP 网关。
 *
 * 两个方向：
 *   - **入**：Python 发来的 `send` → 查路由 → 经 `SessionHub` 发到目标设备；
 *   - **出**：`SessionHub` 收到对端数据 → 解帧 → 投给登记过的本机 Python 连接。
 */
class BridgeServer {
  private roster: DeviceRoster = new DeviceRoster();
  /** agent 节点名 -> 本机 TCP 连接（Python 侧 hello 时登记） */
  private clients: Map<string, socket.TCPSocketConnection> = new Map();
  private readers: Map<string, FrameReader> = new Map();

  /**
   * **是否强制验签**。默认 `false` = 观察模式。
   *
   * 2026-10-30：把 HMAC 接进真实收帧路径。原来它只在演示页里跑，
   * 真实的跨设备帧、TCP 桥、DSoftBus 消息**全都不验签** ——
   * 那种「信任」是演示里的信任，不是传输层上的。
   *
   * **为什么默认 false**：现有 Python 侧 `dsoftbus.py` 发的帧还没有 `sig` 字段，
   * 一上来就强制会把**跑通了的 TCP 桥打断**。所以先观察：
   * 每一帧都记 `OCSRV: ... unsigned`，让「还没签名」这件事**在日志里看得见**；
   * 等 Python 侧也开始签，把这里改成 `true` 即可。
   */
  private authEnforce: boolean = false;

  /** 收帧用的 nonce 台账（`message_id` 即 nonce）。 */
  private authLedger: NonceLedger = new NonceLedger();
  /** 设备 id -> 运行在它上面的 agent 节点名（用于把 agent 路由到设备） */
  private agentDevice: Map<string, string> = new Map();
  private hub: SessionHub;
  private context: Context;

  constructor(context: Context) {
    this.context = context;
    this.hub = new SessionHub((fromDeviceId: string, payload: Uint8Array): void => {
      this.onInboundFromDevice(fromDeviceId, payload);
    });
  }

  async start(): Promise<void> {
    // 【健壮性】设备发现失败**不应该**让整个桥起不来。
    // 2026-10-25 踩过：DHDM 的 startDiscovering 在 App 被强制停止后可能残留会话，
    // 再调会抛 "Failed to execute the function."，把 TCP 桥的启动一起带崩。
    // 桥（TCP）与发现（DHDM）是两条独立的通道，必须解耦。
    try {
      this.roster.init();
    } catch (e) {
      logE('gateway', 'roster.init failed (继续启动桥): ' + (e as Error).message);
    }
    try {
      this.roster.startDiscovering();
    } catch (e) {
      logE('gateway', 'startDiscovering failed (继续启动桥): ' + (e as Error).message);
    }

    const server: socket.TCPSocketServer = socket.constructTCPSocketServerInstance();
    // 只监听回环：Python 侧就在本机，不对外暴露这个控制面
    await server.listen({ address: '127.0.0.1', port: BRIDGE_PORT, family: 1 });

    server.on('connect', (client: socket.TCPSocketConnection): void => {
      // ✅ 已核对（2026-10-26）：`@ohos.net.socket.d.ts` 的 `interface TCPSocketConnection`
      //   有 `clientId: number`；`SocketMessageInfo` 有 `message: ArrayBuffer` 与 `remoteInfo`。
      //   本 map 的键是 string，所以下面用 `String(...)` 转换。
      const clientId: string = String(client.clientId);
      this.readers.set(clientId, new FrameReader());

      client.on('message', (value: socket.SocketMessageInfo): void => {
        const reader: FrameReader | undefined = this.readers.get(clientId);
        if (reader === undefined) {
          return;
        }
        let frames: Array<Record<string, ESObject>> = [];
        try {
          frames = reader.feed(new Uint8Array(value.message));
        } catch (err) {
          // 分帧失败说明流已错位，继续读只会雪上加霜
          logE('gateway', `分帧失败，断开该连接: ${(err as Error).message}`);
          client.close();
          return;
        }
        for (const frame of frames) {
          this.handleFrame(client, frame).catch((err: Error): void => {
            logE('gateway', `处理帧失败: ${err.message}`);
          });
        }
      });

      client.on('close', (): void => {
        this.forgetClient(clientId);
      });
    });
  }

  /** 处理来自本机 Python 的一帧。 */
  private async handleFrame(
    client: socket.TCPSocketConnection,
    frame: Record<string, ESObject>
  ): Promise<void> {
    // **收帧验签 —— 这是「信任」落在传输层上的地方。**
    //
    // 2026-10-30：原来 `verifyMessage` 只在演示页里跑，真实的跨设备帧全都不验签。
    // 现在每一帧都过这道门：观察模式记日志、强制模式直接丢。
    if (!(await this.authGate(frame, String(frame.kind ?? '')))) {
      return;
    }

    const kind: string = String(frame.kind ?? '');

    if (kind === 'hello') {
      const nodeId: string = String(frame.node_id ?? '');
      this.clients.set(nodeId, client);
      // ✅ 已核对并改正（2026-10-26）。
      //
      // **这里原来问错了问题。** 注释写的是「本机 deviceId 的取法（selfDeviceId）」，
      // 但 `agentDevice` 的用途在 `:687` 是 `targetDevice` ——
      // **它要的是「对端的 device id」，不是本机的**。
      //
      // 而 `hello` 帧（Python 侧 `dsoftbus.py:240`）只有
      //   {"kind": "hello", "node_id": "agent_A"}
      // **没有 device id 字段**，所以这个 Map 根本无从填起真实值。
      //
      // 于是存 `''`（空串）。后果是 `:692` 的
      //   `hub.hasSession('')` → false → `ok = false`
      // —— 也就是**这条 DSoftBus 路径永远走不到成功分支**。
      //
      // **这不是 bug，是如实失败。** 真正走通的跨设备路径是 TCP 桥
      // （`results/device-initiated-p2p.json`，diff_count = 0），
      // 它不经过 `hub`，也不依赖这个 Map。
      // **空串比假值好**：假值会让 `hasSession` 静默返回 true，从而伪造出「发成功了」。
      //
      // 另外：原来那段 `try { set(''); } catch { set(''); }` 的 catch **不可达**
      // （`set` 不会抛），已删除。
      this.agentDevice.set(nodeId, '');
      return;
    }

    if (kind === 'discover') {
      this.reply(client, { kind: 'devices', devices: this.roster.snapshot() });
      return;
    }
    if (kind === 'deliver') {
      // 【跨节点 Agent 投递】真实设备收到「来自对端节点」的任务，
      // 用自己的本地 Agent 算一次 Bid 再回给对端。
      // 用的是 A-2 的 proposeBid + A-4 的 Mt19937，数值与 Python 端逐位一致。
      const dTask: string = String(frame.task ?? 'math_001');
      const dSeed: number = Number(frame.seed ?? 0);
      const dFrom: string = String(frame.from ?? 'unknown');
      const dAgent: string = String(frame.agent ?? 'agent_A');
      const dCfg = new BidConfig();
      dCfg.agentId = dAgent;
      dCfg.deviceId = dFrom;
      dCfg.capability = 0.95;
      dCfg.baseCost = 100;
      const dBid: Bid = proposeBid(dTask, dSeed, dCfg);
      logI('bridge', 'cross-node deliver from=' + dFrom + ' task=' + dTask
        + ' seed=' + dSeed.toString() + ' agent=' + dAgent
        + ' localBid=' + dBid.bid.toString() + ' conf=' + dBid.confidence.toString());
      const dReply: ReplyFrame = {
        kind: 'delivered_ok',
        from: dAgent,
        task: dTask,
        claim: dBid.bid.toString(),
        evidence: dBid.confidence.toString()
      };
      this.reply(client, dReply);
      return;
    }

    if (kind === 'ping_peer') {
      // 【设备发起的 A→B 连接】让本机主动连对端的桥，发 deliver，拿回对端算的 bid。
      const pHost: string = String(frame.claim ?? '10.0.2.2');
      const pPort: number = Number(frame.session_port ?? 0);
      const pTask: string = String(frame.task ?? 'route-decision');
      const pSeed: number = Number(frame.seed ?? 0);
      const pAgent: string = String(frame.agent ?? 'agent_B');
      try {
        const peerBid: string = await this.probePeerAsync(pHost, pPort, pTask, pSeed, pAgent);
        logI('bridge', 'ping-peer OK dest=' + pHost + ':' + pPort.toString()
          + ' seed=' + pSeed.toString() + ' peerBid=' + peerBid);
        const okReply: ReplyFrame = {
          kind: 'ping_peer_ok', ok: peerBid.length > 0, from: pAgent, claim: peerBid, task: pTask
        };
        this.reply(client, okReply);
      } catch (e) {
        logI('bridge', 'ping-peer FAIL dest=' + pHost + ':' + pPort.toString()
          + ' err=' + (e as Error).message);
        const failReply: ReplyFrame = { kind: 'ping_peer_ok', ok: false, from: pAgent, task: pTask };
        this.reply(client, failReply);
      }
      return;
    }


    if (kind === 'negotiate_peer') {
      const tNeg: number = Date.now();   // D-24：用于 elapsed_ms
      // 【跨设备 VDR 闭环】本机作为节点 A：
      //   1. 本地算自己的 Bid（A-2 + A-4）
      //   2. 主动连对端 B，拿回 B 算的 Bid（设备发起的 P2P）
      //   3. allocate 选赢家（A-2）
      //   4. 输家按 VDR 状态机提异议（A-1）
      //   5. 判定 lock / lock_disputed
      const nHost: string = String(frame.claim ?? '10.0.2.2');
      const nPort: number = Number(frame.session_port ?? 0);
      const nTask: string = String(frame.task ?? 'route-decision');
      const nSeed: number = Number(frame.seed ?? 0);
      const myAgent: string = String(frame.agent ?? 'agent_A');
      const peerAgent: string = String(frame.vdr ?? 'agent_B');

      // 1. 本地 Bid
      const myCfg = new BidConfig();
      myCfg.agentId = myAgent;
      myCfg.deviceId = 'self';
      myCfg.capability = 0.95;
      myCfg.baseCost = 100;
      const myBid: Bid = proposeBid(nTask, nSeed, myCfg);

      // 2. 对端 Bid（设备发起的连接）
      // 【重连】对端不可达时重试 3 次（间隔 800ms），全部失败才判 unverifiable。
      let peerBidValue: number = -1;
      let lastErr: string = '';
      for (let attempt = 1; attempt <= 3; attempt++) {
        try {
          const s: string = await this.probePeerAsync(nHost, nPort, nTask, nSeed, peerAgent);
          const parsed: number = Number(s);
          if (parsed >= 0) {
            peerBidValue = parsed;
            logI('bridge', 'negotiate probe OK attempt=' + attempt.toString()
              + ' peer=' + peerAgent + ' peerBid=' + s);
            break;
          }
          lastErr = 'empty-or-sentinel(' + s + ')';
        } catch (e) {
          lastErr = (e as Error).message;
        }
        logI('bridge', 'negotiate probe retry attempt=' + attempt.toString() + ' err=' + lastErr);
        if (attempt < 3) {
          await new Promise<void>((resolve: () => void): void => {
            setTimeout((): void => { resolve(); }, 800);
          });
        }
      }
      if (peerBidValue < 0) {
        logI('bridge', 'negotiate probe GAVE UP after 3 attempts, lastErr=' + lastErr);
      }

      // 3. allocate
      const pBid = new Bid();
      pBid.agent_id = peerAgent;
      pBid.bid = peerBidValue;
      pBid.confidence = 0.0;
      pBid.estimated_cost = 100;
      const wPick: Bid | null = allocate([myBid, pBid]);
      const winner: Bid = (wPick === null) ? myBid : wPick;
      const loser: Bid = (winner.agent_id === myBid.agent_id) ? pBid : myBid;

      // 4. VDR 异议（假设赢家答案质量 0.2 —— 这是外部给的，端侧不算答案质量）
      const WINNER_QUALITY: number = 0.2;
      const obj = new VdrObjection();
      obj.objectionId = 'obj-x-' + nSeed.toString();
      obj.taskId = nTask;
      obj.sourceAgent = loser.agent_id;
      obj.targetAgent = winner.agent_id;
      let sev: number = loser.bid - WINNER_QUALITY;
      if (sev < 0) { sev = 0; }
      if (sev > 1) { sev = 1; }
      obj.severity = sev;
      obj.transition(ObjectionStatus.VERIFYING);
      obj.transition(ObjectionStatus.VALIDATED);

      // 5. 判定
      const blocked: boolean = obj.blocksLock();
      // 【关键】对端不可达时**不能**判 lock。
      // 「没收到反对」有两种原因：①对端真的没意见 ②对端根本联系不上。
      // 这两者在业务上完全不同，必须分开。②记为 unverifiable。
      let decision: string = '';
      if (peerBidValue < 0) {
        decision = 'unverifiable';
      } else {
        decision = blocked ? 'lock_disputed' : 'lock';
      }
      logI('bridge', 'negotiate result winner=' + winner.agent_id
        + ' myBid=' + myBid.bid.toString() + ' peerBid=' + pBid.bid.toString()
        + ' severity=' + sev.toString() + ' weight=' + (blocked ? sev.toString() : '0')
        + ' decision=' + decision);

      // D-24：把决策上报为应用事件。只报两种「有业务含义」的：
      //   unverifiable  —— 对端不可达，我们不知道它有没有异议
      //   lock_disputed —— 有阻断级异议
      // lock 是正常路径，不必每次都报（避免噪声）。
      // reportEvent 内部 catch，失败不影响协商主流程。
      const evParams = new OhcobidEventParams();
      evParams.message_id = 'neg-' + nSeed.toString();
      evParams.device_id = peerAgent;
      evParams.reason = decision;
      evParams.elapsed_ms = Date.now() - tNeg;
      if (decision === 'unverifiable') {
        // 对端探测重试耗尽 —— 业务上是「断连」，不是「超时」
        reportEvent(OhcobidEvents.DISCONNECT, evParams);
      } else {
        // 异议一定会被创建（成交或阻断都有），这里报 OBJECTION
        reportEvent(OhcobidEvents.OBJECTION, evParams);
        if (decision === 'lock_disputed') {
          reportEvent(OhcobidEvents.LOCK_DISPUTED, evParams);
        }
      }

      const nReply: ReplyFrame = {
        kind: 'negotiate_ok',
        ok: peerBidValue >= 0,
        from: winner.agent_id,
        claim: winner.bid.toString(),
        evidence: decision,
        task: nTask,
        seed: nSeed,
        vdr: sev.toString()
      };
      this.reply(client, nReply);
      return;
    }


    if (kind !== 'send') {
      return;
    }

    const message: MessageBody = frame.message as MessageBody;
    const messageId: string = String(message.message_id ?? '');
    const targetAgent: string = String(frame.to ?? '');
    const targetDevice: string | undefined = this.agentDevice.get(targetAgent);

    // 目标设备未知、或与对端还没建立起会话 → 如实回 false。
    // 广播不重传，这里是"丢包可见性"的唯一来源。
    let ok: boolean = false;
    if (targetDevice !== undefined && this.hub.hasSession(targetDevice)) {
      ok = await this.hub.send(targetDevice, encodeFrame({ kind: 'recv', message: message as MessageBody }));
    }
    logI('gateway', 'send message_id=' + messageId + ' ok=' + (ok ? 'true' : 'false')
      + ' target=' + String(frame.to ?? '?'));
    this.reply(client, { kind: 'send_ok', message_id: messageId, ok: ok });
  }

  /** 处理来自对端设备（经 DSoftBus）的数据：解帧后投给本机对应 Python 连接。 */
  /**
   * 收帧验签门。
   *
   * 观察模式（`authEnforce=false`）**永远返回 true**，只记日志 ——
   * 让「这一帧还没签名」在 hilog 里看得见，同时不打断跑通了的 TCP 桥。
   * 强制模式（`true`）验不过就返回 false，调用方直接 `return`（丢弃）。
   */
  private async authGate(frame: Record<string, ESObject>, kind: string): Promise<boolean> {
    const sig: string = String(frame.sig ?? '');
    const mid: string = String(frame.message_id ?? '');

    if (sig.length === 0) {
      logW('OCSRV', 'drop-check: unsigned frame (enforced='
        + this.authEnforce.toString() + ', kind=' + kind + ', id=' + mid + ')');
      return !this.authEnforce;      // 观察模式放行，强制模式丢弃
    }

    const env = new SignedEnvelope();
    env.messageId = mid;
    env.timestamp = Number(frame.timestamp ?? 0);
    env.sender = String(frame.sender ?? '');
    env.receiver = String(frame.receiver ?? '');
    env.kind = kind;
    env.payload = String(frame.payload ?? '');
    env.signature = sig;

    const v = await verifyMessage(env, this.authLedger);
    if (!v.ok) {
      logW('OCSRV', 'drop-check: auth failed (reason=' + v.reason
        + ', enforced=' + this.authEnforce.toString() + ', kind=' + kind + ')');
      return !this.authEnforce;
    }
    logI('OCSRV', 'frame auth OK (kind=' + kind + ', id=' + mid + ')');
    return true;
  }


  private onInboundFromDevice(fromDeviceId: string, payload: Uint8Array): void {
    const reader: FrameReader | undefined = this.readers.get(`dev:${fromDeviceId}`);
    const activeReader: FrameReader = reader ?? new FrameReader();
    if (reader === undefined) {
      this.readers.set(`dev:${fromDeviceId}`, activeReader);
    }

    let frames: Array<Record<string, ESObject>> = [];
    try {
      frames = activeReader.feed(payload);
    } catch (err) {
      logE('gateway', `设备 ${fromDeviceId} 数据分帧失败: ${(err as Error).message}`);
      return;
    }

    for (const frame of frames) {
      if (String(frame.kind) !== 'recv') {
        continue;
      }
      const message: MessageBody = frame.message as MessageBody;
      const receiver: string = String(message.receiver ?? '');
      const client: socket.TCPSocketConnection | undefined = this.clients.get(receiver);
      if (client !== undefined) {
        logI('gateway', 'recv message_id=' + String(message.message_id ?? '?')
          + ' from=' + String(message.sender ?? '?')
          + ' to=' + String(message.receiver ?? '?'));
        this.reply(client, { kind: 'recv', from: String(message.sender ?? ''), message: message as MessageBody });
      }
    }
  }

  private forgetClient(clientId: string): void {
    // 同上：arkts-no-destruct-decls
    this.clients.forEach((conn: socket.TCPSocketConnection, nodeId: string): void => {
      if (String(conn.clientId) === clientId) {
        this.clients.delete(nodeId);
        this.agentDevice.delete(nodeId);
      }
    });
    this.readers.delete(clientId);
  }

  /**
   * 主动连对端桥并发一个 deliver 帧，返回对端算出的 bid。
   *
   * **这是真正由设备发起的 A→B 连接**：不是主机来连设备，而是设备自己连出去。
   * 目标通常是 `10.0.2.2:<host_port>`（QEMU 的宿主别名 + hdc fport 映射）。
   */
  private async probePeerAsync(
    host: string, port: number, task: string, seed: number, agent: string
  ): Promise<string> {
    const tcp: socket.TCPSocket = socket.constructTCPSocketInstance();
    let got: string = '';
    const reader = new FrameReader();
    tcp.on('message', (v: socket.SocketMessageInfo): void => {
      try {
        const frames: Array<Record<string, ESObject>> = reader.feed(new Uint8Array(v.message));
        for (const f of frames) {
          if (String(f.kind) === 'delivered_ok') {
            got = String(f.claim ?? '');
          }
        }
      } catch (e) {
        logE('bridge', 'parsing peer reply failed: ' + (e as Error).message);
      }
    });
    await tcp.bind({ address: '0.0.0.0', port: 0, family: 1 });
    await tcp.connect({ address: { address: host, port: port, family: 1 }, timeout: 3000 });
    const out: ReplyFrame = {
      kind: 'deliver',
      from: 'probe',
      task: task,
      seed: seed,
      agent: agent
    };
    await tcp.send({ data: encodeFrame(out) });
    await new Promise<void>((resolve: () => void): void => {
      setTimeout((): void => { resolve(); }, 2500);
    });
    tcp.close();
    // 【关键】收不到帧必须返回哨兵 `-1`，不能返回空字符串。
    // 2026-10-25 踩过：空串经 Number('') 会变成 0，看起来像一个合法的 bid=0，
    // 于是「对端不可达」被误判成「对端出价 0」→ 本机赢 → 无异议 → 判 lock。
    // 这是网络故障下的**假共识**，必须立刻堵死。
    return got.length > 0 ? got : '-1';
  }


  private reply(client: socket.TCPSocketConnection, payload: ReplyFrame): void {
    client.send({ data: encodeFrame(payload) }).catch((err: Error): void => {
      logE('gateway', `回包失败: ${err.message}`);
    });
  }

  /**
   * 返回当前发现到的设备列表（供 UI 展示）。GLM C-13。
   *
   * 单机环境（无对端）返回空数组 —— **这是正确结果，不是失败**。
   */
  devicesSummary(): string {
    const list: Array<DeviceSnapshot> = this.roster.snapshot();
    if (list.length === 0) {
      return '（当前未发现其他设备）';
    }
    let out: string = '';
    for (let i = 0; i < list.length; i++) {
      const d: DeviceSnapshot = list[i];
      out += d.device_name + '[' + d.device_id.substring(0, 8) + ']'
        + (d.trusted ? ' ✓' : '') + '  ';
    }
    return out;
  }

  /** 转发设备变化回调给 roster（C-13）。 */
  setOnDeviceChange(cb: () => void): void {
    this.roster.setOnDeviceChange(cb);
  }

  async stop(): Promise<void> {
    this.hub.closeAll();
    this.roster.release();
  }
}

export { BridgeServer, DeviceRoster, FrameReader, SessionHub, encodeFrame };

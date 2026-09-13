/**
 * OH-CoBid Lite · OpenHarmony 侧 DSoftBus 网关（骨架）
 * ==================================================
 *
 * ⚠️ **重要：本文件未经编译、未经设备验证。**
 *
 *    它是依据 OpenHarmony 6.0 官方 API 文档写出的**骨架**，用于：
 *      1. 固定"设备侧要做什么"的规格，使 Python 侧与设备侧的契约可见；
 *      2. 作为设备条件具备后实现工作的起点。
 *
 *    **它不构成"已在 OpenHarmony 上验证通过"的任何证据。**
 *    标注 `【待核对】` 的地方是文档没有完全说清、必须在 DevEco 中对着
 *    API 声明文件确认的细节。
 *
 * 职责：把 `src/ohcobid/transport/dsoftbus.py` 定义的桥接协议接到 DSoftBus 上。
 * 协议规格见 `adapters/ohos/README.md` 第二节（4 字节大端长度前缀 + 6 种 kind）。
 *
 * 分两段看：
 *   A. 分帧与桥接服务端 —— 与 DSoftBus 无关，纯粹是 TCP 转发；
 *   B. DSoftBus 适配     —— 设备发现、信任绑定、数据传输三件事。
 */

import { distributedDeviceManager } from '@kit.DistributedServiceKit';
import { socket } from '@kit.NetworkKit';
import { BusinessError } from '@kit.BasicServicesKit';

const BRIDGE_PORT: number = 9527;
const BUNDLE_NAME: string = 'com.example.ohcobid';
/** 单帧上限，必须与 Python 侧 MAX_FRAME_BYTES 一致 */
const MAX_FRAME_BYTES: number = 1 << 20;

// ============================================================ A. 分帧

/**
 * 编码为 `[4 字节大端长度][UTF-8 JSON]`。
 *
 * 必须与 Python 侧 `encode_frame` **逐字节一致**——长度前缀写错字节序，
 * 对端就会把消息长度读成一个天文数字然后卡死。
 */
function encodeFrame(payload: Record<string, Object>): ArrayBuffer {
  const body: Uint8Array = new util.TextEncoder().encodeInto(JSON.stringify(payload));
  const frame: ArrayBuffer = new ArrayBuffer(4 + body.length);
  const view: DataView = new DataView(frame);
  view.setUint32(0, body.length, false); // false = 大端
  new Uint8Array(frame, 4).set(body);
  return frame;
}

/**
 * 从字节流里切出完整帧，返回剩余的不完整字节（"半包"）。
 *
 * 这是自己实现协议最容易错的一处：TCP 不保证一次收到一帧，
 * 也不保证一帧只收一次。必须用 carry（残留缓冲）跨调用拼接。
 */
class FrameReader {
  private carry: Uint8Array = new Uint8Array(0);

  /** 喂入新数据，返回本次能切出的所有完整帧。 */
  feed(chunk: Uint8Array): Array<Record<string, Object>> {
    const merged = new Uint8Array(this.carry.length + chunk.length);
    merged.set(this.carry);
    merged.set(chunk, this.carry.length);

    const frames: Array<Record<string, Object>> = [];
    let offset = 0;
    while (merged.length - offset >= 4) {
      const view = new DataView(merged.buffer, merged.byteOffset + offset);
      const length = view.getUint32(0, false);
      if (length > MAX_FRAME_BYTES) {
        throw new Error(`帧长度非法: ${length}`);
      }
      if (merged.length - offset - 4 < length) {
        break; // 半包，等后续数据
      }
      const body = merged.subarray(offset + 4, offset + 4 + length);
      frames.push(JSON.parse(new util.TextDecoder().decode(body)));
      offset += 4 + length;
    }
    this.carry = merged.subarray(offset);
    return frames;
  }
}

// ============================================================ B1. 设备发现与信任

/** 对应 Python 侧 `DeviceInfo`；`trusted` 区分「看得见」与「能通信」。 */
interface DeviceSnapshot {
  device_id: string;
  device_name: string;
  device_type: number;
  network_id: string;
  trusted: boolean;
}

class DeviceRoster {
  private manager: distributedDeviceManager.DeviceManager | null = null;
  private visible: Map<string, DeviceSnapshot> = new Map();

  /** 初始化设备管理器并订阅发现/状态事件。 */
  init(): void {
    this.manager = distributedDeviceManager.createDeviceManager(BUNDLE_NAME);

    this.manager.on('discoverSuccess', (data: distributedDeviceManager.DiscoverSuccessEvent) => {
      const info = data.device;
      this.visible.set(info.deviceId, {
        device_id: info.deviceId,
        device_name: info.deviceName,
        device_type: info.deviceType,
        network_id: info.networkId,
        // 被发现 ≠ 已信任：先按不可信记，等 bindTarget 成功后再置 true
        trusted: false,
      });
    });

    this.manager.on('deviceStateChange', (data) => {
      // action: 0 UNKNOWN / 1 AVAILABLE / 2 UNAVAILABLE
      // AVAILABLE 表示 DDS 已同步、可用于分布式服务 —— 此时才真正"能通信"
      const existing = this.visible.get(data.device.deviceId);
      if (existing !== undefined) {
        this.visible.set(data.device.deviceId, {
          device_id: existing.device_id,
          device_name: existing.device_name,
          device_type: existing.device_type,
          network_id: existing.network_id,
          trusted: data.action === 1,
        });
      }
    });
  }

  /** 启动发现。注意：单次发现持续 2 分钟、上限 99 台，返回的是**快照**。 */
  startDiscovering(): void {
    if (this.manager === null) {
      return;
    }
    // 【待核对】discoverParam / filterOptions 的字段名与取值范围以 API 声明文件为准
    this.manager.startDiscovering({ discoverTargetType: 1 });
  }

  stopDiscovering(): void {
    this.manager?.stopDiscovering();
  }

  /** 信任绑定。**必须成功才可能真正发消息**；会弹系统 UI 让用户确认 PIN。 */
  bind(deviceId: string): Promise<void> {
    return new Promise<void>((resolve, reject) => {
      if (this.manager === null) {
        reject(new Error('设备管理器未初始化'));
        return;
      }
      // bindType: 1 = PIN 码方式
      this.manager!.bindTarget(deviceId, { bindType: 1 }, (err: BusinessError) => {
        if (err) {
          reject(new Error(`bindTarget 失败: ${err.code} ${err.message}`));
          return;
        }
        const existing = this.visible.get(deviceId);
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

  release(): void {
    this.manager?.off('discoverSuccess');
    this.manager?.off('deviceStateChange');
  }
}

// ============================================================ B2. 桥接服务端

/**
 * 面向 Python 侧的 TCP 网关：把桥接协议翻译成上面那些 DSoftBus 调用。
 *
 * 【待核对】OpenHarmony 的 TCP 服务端 API 形如
 *   `socket.constructTCPSocketServerInstance()` / `on('connect')` /
 *   `on('message')` / `send(...)`，具体签名与回调载荷以 API 声明文件为准。
 *   此处按文档写出结构，细节需在 DevEco 中补齐。
 */
class BridgeServer {
  private roster: DeviceRoster = new DeviceRoster();
  private clients: Map<string, socket.TCPSocketConnection> = new Map();
  private readers: Map<string, FrameReader> = new Map();

  async start(): Promise<void> {
    this.roster.init();
    this.roster.startDiscovering();

    const server = socket.constructTCPSocketServerInstance();
    await server.listen({ address: '127.0.0.1', port: BRIDGE_PORT, family: 1 });

    server.on('connect', (client: socket.TCPSocketConnection) => {
      client.on('message', (value: socket.SocketMessageInfo) => {
        const reader = this.readers.get(client.clientId) ?? new FrameReader();
        this.readers.set(client.clientId, reader);
        for (const frame of reader.feed(new Uint8Array(value.message))) {
          this.handleFrame(client, frame).catch((error: Error) => {
            console.error(`处理帧失败: ${error.message}`);
          });
        }
      });

      client.on('close', () => {
        // 断开时按 node_id 摘除，避免把消息发给已消失的节点
        for (const [nodeId, conn] of this.clients) {
          if (conn === client) {
            this.clients.delete(nodeId);
          }
        }
        this.readers.delete(client.clientId);
      });
    });
  }

  private async handleFrame(
    client: socket.TCPSocketConnection,
    frame: Record<string, Object>
  ): Promise<void> {
    const kind = String(frame['kind'] ?? '');

    if (kind === 'hello') {
      this.clients.set(String(frame['node_id']), client);
      return;
    }

    if (kind === 'discover') {
      this.reply(client, { kind: 'devices', devices: this.roster.snapshot() });
      return;
    }

    if (kind === 'send') {
      const message = frame['message'] as Record<string, Object>;
      const messageId = String(message['message_id'] ?? '');
      const targetId = String(frame['to'] ?? '');
      const target = this.clients.get(targetId);

      // ⚠️ ok 必须如实回传：Python 侧靠它统计 broadcast_drops。
      //    永远回 true 会让链路劣化在实验里完全不可见。
      const ok = target !== undefined && this.isTrusted(targetId);
      this.reply(client, { kind: 'send_ok', message_id: messageId, ok: ok });

      if (ok && target !== undefined) {
        // 【待核对】真实实现应经 abilityConnectionManager 的 sendData 发出（ArrayBuffer），
        //          而不是直接在本进程内转发 —— 那样就没有走 DSoftBus 了。
        this.reply(target, { kind: 'recv', from: String(message['sender'] ?? ''), message: message });
      }
    }
  }

  private isTrusted(nodeId: string): boolean {
    return this.roster.snapshot().some((item) => item.device_id === nodeId && item.trusted);
  }

  private reply(client: socket.TCPSocketConnection, payload: Record<string, Object>): void {
    client.send({ data: encodeFrame(payload) }).catch((error: Error) => {
      console.error(`回包失败: ${error.message}`);
    });
  }
}

export { BridgeServer, FrameReader, encodeFrame, DeviceRoster };

# @ohcobid/framework

OH-CoBid 协商框架的 **HarmonyOS 侧传输层**，以 HAR 共享包形式提供，可被任意鸿蒙应用引用。

## 它是什么

一层与业务无关的传输抽象：把协商报文从一处送到另一处，把收到的帧原样交给调用方。上层不需要知道底下走的是 loopback 还是软总线。

## 出口

| 符号 | 作用 |
|---|---|
| `encodeFrame(payload)` | 把对象编成带 4 字节大端长度前缀的帧 |
| `FrameReader` | 从字节流里切出完整帧（处理粘包与半包） |
| `DeviceRoster` | 设备名册：谁在线、谁可用 |
| `SessionHub` | 会话：按设备开启、按设备发送 |
| `BridgeServer` | 接收端：起监听、收帧、回执 |

## 怎么用

```json5
// 你的模块的 oh-package.json5
{
  "dependencies": {
    "@ohcobid/framework": "file:../ohcobid-framework"
  }
}
```

```typescript
import { BridgeServer, SessionHub, encodeFrame } from '@ohcobid/framework';

// 接收端
const server = new BridgeServer();
server.start();
server.handleFrame((deviceId: string, payload: Record<string, Object>) => {
  // 业务处理，框架不关心内容
});

// 发送端
const hub = new SessionHub();
const frame = encodeFrame({ type: 'bid', taskId: 't-001' });
hub.send(deviceId, frame);
```

## 边界

这一层**不做**协商决策、不做模型调用、不存业务状态。它只负责「把字节送到」。判定逻辑在主机侧的 Python 协议层（`src/ohcobid/protocol/`），两者通过同一套报文格式对接。

## 编译验证

本包不依赖 DevEco：每个 `.ets` 都用 OpenHarmony SDK 自带的 `es2abc` 编译验证过，命令见仓库 `ohos-app/verify-structure.py` 的 har 检查段。

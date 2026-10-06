# 平板运行手册（零签名路径，今天就能跑）

目标：在华为 MatePad（HarmonyOS）上打开 OH-CoBid-Lite 的**只读控制台**，看到真实的协商与异议状态。

## 一、主机侧（跑引擎控制台）

```bash
cd OH-CoBid-Lite
python tools/dashboard_v2_server.py --host 0.0.0.0 --port 8001 --allow-run
# 数据只读；--allow-run 打开「由平板发起一次协商」的受控端点（默认关闭，只跑固定命令并写审计）
```

- `--host 0.0.0.0` 是必须的：默认只监听 `127.0.0.1`，平板访问不到。
- 记住主机的**局域网 IP**：本机为 `192.168.43.236`（WLAN）。用 `ipconfig` 复核，取与平板同网段的那个。

## 二、平板侧（浏览器打开）

1. 确认平板与主机连**同一个 WiFi**。
2. 平板浏览器输入：`http://192.168.43.236:8001`
3. 若打不开，按顺序查：
   - Windows 防火墙是否放行 Python：`控制面板 > Windows Defender 防火墙 > 允许应用`，勾选 Python 的**专用网络**；
   - 或临时放行端口：`netsh advfirewall firewall add rule name="ohcobid-8001" dir=in action=allow protocol=TCP localport=8001`
   - 主机与平板是否在同一网段（`192.168.43.x`）；
   - 主机上先自测：浏览器打开 `http://127.0.0.1:8001` 是否能显示。

## 三、留证（按你的取证原则：只认服务端证据）

平板访问后，在主机侧抓**服务端证据**：请求来源 IP、User-Agent 原文、请求路径与时间。
控制台日志即为服务端记录（`ThreadingHTTPServer` 的访问日志），把它连同截图一起存档：

```bash
python tools/dashboard_v2_server.py --host 0.0.0.0 --port 8001 2>&1 | Tee-Object -FilePath logs\tablet-access.log
```

> 注意：UA 只能证明"这台设备访问过控制台页面"。
> **不能**据此声称 Agent 运行在该设备上、DSoftBus 连接到了该设备、算法在平板上执行，或已在 OpenHarmony 真机部署。

## 四、可选：装成 App（需要你的华为账号签名）

见 [`ohos-app/README-BUILD.md`](../ohos-app/README-BUILD.md)（DevEco 自动签名 → 出 HAP → `hdc install`）。

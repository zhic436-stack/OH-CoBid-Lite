# 鸿蒙运行手册（零签名路径，今天就能跑）

目标：在鸿蒙设备上打开 OH-CoBid-Lite 的**只读控制台**，看到真实的协商与异议状态。

> **两条路径，先看这条**（这是**唯一实际验证过**的）：
>
> ### 模拟器路径（OpenHarmony 7.0.0.105，本机实测）
>
> ```powershell
> # 1) 起模拟器（可用的 AVD：MatePad Pro 13 / Mate X7 / MateBook Pro / Mate 90 Pro）
> & "D:\DevEco Studio\tools\emulator\Emulator.exe" -start "MatePad Pro 13"
> # 约 10–45 秒后：
> & "D:\DevEco Studio\sdk\default\openharmony\toolchains\hdc.exe" list targets
> #   → 127.0.0.1:5555
>
> # 2) 装 App（未签名 HAP 被模拟器接受）
> hdc install -r deliverables/OH-CoBid-Lite-terminal-unsigned.hap
>
> # 3) 启动（网关会在 App 启动时自动起，不需要点进某个页面）
> hdc shell aa start -a EntryAbility -b com.ohcobid.lite.terminal
>
> # 4) 看日志（业务域 0xC0B1）
> hdc shell "hilog -x | grep -i C0B1 | head -20"
> #   预期看到：gateway: startDiscovering issued / appevent: reported OHCOBID_APP_START / ability: bridge auto-start OK
> ```
>
> **模拟器上的已知限制**：双模拟器各自 NAT（都拿到 `10.0.2.15`），
> `nStackX` 组播发现不通 ⇒ DSoftBus 会话建不起来、hichain 无从绑定。
> 跨设备要用 `hdc fport` 把桥映射到宿主，让设备经 `10.0.2.2` 连过去 —— 走的是 **TCP 桥，不是 DSoftBus**。
> 完整实测见 `docs/evidence/dual-device-vdr-d24-20261026.txt`。
>
> ---
>
> **下面是另一条路径**：在华为 MatePad（HarmonyOS 商业版）上用**浏览器**打开只读控制台。
> 这条不装 App、不碰分布式能力，只能说明「设备访问过控制台页面」。

## 一、主机侧（跑引擎控制台）

```bash
cd OH-CoBid-Lite
python tools/dashboard_v2_server.py --host 0.0.0.0 --port 8001 --allow-run
# 数据只读；--allow-run 打开「由鸿蒙发起一次协商」的受控端点（默认关闭，只跑固定命令并写审计）
```

- `--host 0.0.0.0` 是必须的：默认只监听 `127.0.0.1`，鸿蒙访问不到。
- 记住主机的**局域网 IP**。**不要照抄任何写死的 IP**（会漂）：用 `ipconfig` 现查，取与鸿蒙同一网段的那个 IPv4。

## 二、鸿蒙侧（浏览器打开）

1. 确认鸿蒙与主机连**同一个 WiFi**。
2. 鸿蒙浏览器输入：`http://<上面查到的那个 IP>:8001`
3. 若打不开，按顺序查：
   - Windows 防火墙是否放行 Python：`控制面板 > Windows Defender 防火墙 > 允许应用`，勾选 Python 的**专用网络**；
   - 或临时放行端口：`netsh advfirewall firewall add rule name="ohcobid-8001" dir=in action=allow protocol=TCP localport=8001`
   - 主机与鸿蒙是否在同一网段（两者 IPv4 前三段应相同）；
   - 主机上先自测：浏览器打开 `http://127.0.0.1:8001` 是否能显示。

## 三、留证（按你的取证原则：只认服务端证据）

鸿蒙访问后，在主机侧抓**服务端证据**：请求来源 IP、User-Agent 原文、请求路径与时间。
控制台日志即为服务端记录（`ThreadingHTTPServer` 的访问日志），把它连同截图一起存档：

```bash
python tools/dashboard_v2_server.py --host 0.0.0.0 --port 8001 2>&1 | Tee-Object -FilePath logs\tablet-access.log
```

> 注意：UA 只能证明"这台设备访问过控制台页面"。
> **不能**据此声称 Agent 运行在该设备上、DSoftBus 连接到了该设备、算法在鸿蒙上执行，或已在 OpenHarmony 真机部署。

## 四、可选：装成 App（需要你的华为账号签名）

见 [`ohos-app/README-BUILD.md`](../../ohos-app/README-BUILD.md)（DevEco 自动签名 → 出 HAP → `hdc install`）。

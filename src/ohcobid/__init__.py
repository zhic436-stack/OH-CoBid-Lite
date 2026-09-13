"""OH-CoBid Lite：OpenHarmony 分布式设备上的轻量多 Agent 自主协商系统。

三层结构（自下而上）：

- OpenHarmony Layer：设备发现、信任绑定、DSoftBus 跨设备通信（设备侧实现）
- OH-CoBid Layer：Bid -> Calibration -> Allocation -> Cross-check -> Lock
- Research Layer：G0 / G1 / G3 对照实验与质量-成本评价

本包中的协议与实验逻辑**不触网、不依赖外部服务**，可在离线环境下确定性验证。
"""

__version__ = "0.1.0"

__all__ = ["__version__"]

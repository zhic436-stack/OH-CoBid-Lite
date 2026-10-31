# -*- coding: utf-8 -*-
"""节点 ↔ 密钥的登记表（**带代次与设备绑定**）。

## 用法

    >>> reg = KeyRegistry()
    >>> reg.register("agent_A", b"a-secret", device_id="dev-01")
    >>> reg.key_for("agent_A")
    b'a-secret'

未登记的对端会抛 :class:`UnknownPeer` —— **不返回默认密钥**。
返回默认密钥等于「没登记的也放行」，那这个类就没有意义了。

## 2026-10-28 补的三件事（评审第 4 条）

原来这张表只有 `{node_id: key}`。对于一个「可信设备协商」的闭环，它缺三样：

### ① 密钥轮换（代次）

`register` 给的是第 1 代；`rotate` 推进一代，**上一代在宽限期内仍可验证**。

为什么要宽限期：轮换永远有在途消息 —— 发送方用旧密钥签完、还没到，接收方已经换新的了。
不留宽限期，每次轮换都会丢一批在途消息；但宽限期必须**有界**，
否则「旧的永远能验」就等于没轮换。

### ② 密钥与设备身份绑定

每条密钥记录带 `device_id`。关键约束是**不能悄悄改绑**：

    reg.register("agent_A", k1, device_id="dev-01")
    reg.register("agent_A", k2, device_id="dev-02")   # ← 抛 DeviceRebind

「同一个 agent 名换到另一台设备上」是攻击者最想要的一步（接管身份），
所以它必须是一次**显式**动作（`rebind_device=True`），而不是顺手覆盖。

⚠️ **这是配置级绑定，不是硬件证明。** 我们拿不到可信的 `deviceId`
（模拟器里是占位符 `PHONE-001`，见 `docs/evidence/ADAPTATION-EVIDENCE.md`）。
它能防「同一个名字被悄悄搬走」，防不了「一开始就登记了假 device_id」。

### ③ 代次可协商（`kid`）

签名块里带 `kid`（代次号），接收方据此选择用哪一代的密钥验证 ——
这样轮换期间新旧两代能同时被正确验证，而不是「谁先换谁输」。
"""

from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass, field, replace


class UnknownPeer(KeyError):
    """对端没有登记密钥。**这是一条安全边界，不是普通 KeyError。**"""


class DeviceRebind(RuntimeError):
    """同一个节点被静默改绑到另一台设备 —— **这是一次接管尝试的形状**，必须显式。"""


class UnknownKeyGeneration(KeyError):
    """`kid` 指向的代次不存在或已过期 —— 可能是旧消息，也可能是伪造。"""


@dataclass(frozen=True)
class KeyRecord:
    """一代密钥。"""

    key: bytes
    epoch: int
    device_id: str = ""
    #: 单调时钟下的轮换时刻（`time.monotonic()`）。第 1 代记 0.0。
    rotated_at: float = 0.0

    def __repr__(self) -> str:  # pragma: no cover - 排障用，不回显密钥
        return f"KeyRecord(epoch={self.epoch}, device={self.device_id!r})"


class KeyRegistry:
    """节点 ↔ 密钥的登记表。

    未登记的对端会抛 :class:`UnknownPeer` —— **不返回默认密钥**。

    :param rotation_grace_seconds: 轮换后**上一代**还能被验证多久。
        默认 60 秒。设 0 表示轮换即刻生效（会丢在途消息，只适合测试）。
    """

    def __init__(self, *, rotation_grace_seconds: float = 60.0) -> None:
        if rotation_grace_seconds < 0:
            raise ValueError("rotation_grace_seconds 不能为负")
        self._grace = float(rotation_grace_seconds)
        self._current: dict[str, KeyRecord] = {}
        self._previous: dict[str, KeyRecord] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ 登记

    def register(
        self,
        node_id: str,
        key: bytes,
        *,
        device_id: str = "",
        rebind_device: bool = False,
    ) -> KeyRecord:
        """登记（或覆盖）一个节点的密钥。**覆盖会把代次 +1**，旧钥进上一代。

        :param device_id: 该节点所在的设备标识。空串表示「不声明设备」。
        :param rebind_device: 允许把已登记的节点改绑到另一台设备。
            默认 False —— 改绑会抛 :class:`DeviceRebind`。
        :raises DeviceRebind: 节点已绑定到别的设备，且没有显式允许改绑。
        """
        if not node_id:
            raise ValueError("node_id 不能为空")
        if not key:
            raise ValueError("key 不能为空")

        with self._lock:
            prev = self._current.get(node_id)
            if prev is not None and device_id and prev.device_id and device_id != prev.device_id:
                if not rebind_device:
                    raise DeviceRebind(
                        f"节点 {node_id!r} 已绑定到设备 {prev.device_id!r}，"
                        f"现在要绑到 {device_id!r}。"
                        "改绑是一次接管动作，必须显式传 rebind_device=True。"
                    )
            epoch = 1 if prev is None else prev.epoch + 1
            now = time.monotonic()
            record = KeyRecord(
                key=bytes(key),
                epoch=epoch,
                device_id=device_id or (prev.device_id if prev else ""),
                rotated_at=0.0 if prev is None else now,
            )
            if prev is not None:
                # **宽限期从「被取代的那一刻」算起，不是从它被创建时算起。**
                # 写第一版时这里直接把 `prev` 存进去，而第 1 代的 `rotated_at`
                # 是 0.0 —— 于是 `_in_grace` 拿 `monotonic() - 0.0` 去比，
                # 永远超出宽限期，上一代**立刻失效**（轮换变成了硬切换）。
                # 实测：`keys_for` 只剩 {2: k2}，`test_previous_generation_is_available_within_grace` 红。
                self._previous[node_id] = replace(prev, rotated_at=now)
            self._current[node_id] = record
            return record

    def rotate(self, node_id: str, new_key: bytes) -> KeyRecord:
        """推进一代密钥，保留设备绑定。旧钥进上一代并开始计宽限期。"""
        record = self.device_for(node_id)  # 未登记则抛 UnknownPeer
        return self.register(node_id, new_key, device_id=record)

    def unregister(self, node_id: str) -> None:
        """撤销一个节点。撤销后它的消息一律验不过（**连上一代也不再接受**）。"""
        with self._lock:
            self._current.pop(node_id, None)
            self._previous.pop(node_id, None)

    # ------------------------------------------------------------------ 取用

    def key_for(self, node_id: str) -> bytes:
        """取**当前代**密钥。未登记抛 UnknownPeer，不给默认值。"""
        return self._require(node_id).key

    def record_for(self, node_id: str) -> KeyRecord:
        return self._require(node_id)

    def keys_for(self, node_id: str) -> dict[int, bytes]:
        """当前代 + （宽限期内）上一代 → ``{epoch: key}``。

        宽限期过后的上一代**不再返回** —— 否则「旧的永远能验」就等于没轮换。
        """
        with self._lock:
            cur = self._current.get(node_id)
            if cur is None:
                raise UnknownPeer(
                    f"节点 {node_id!r} 没有登记密钥 —— 未登记的对端不予认证"
                )
            out = {cur.epoch: cur.key}
            prev = self._previous.get(node_id)
            if prev is not None and self._in_grace(prev):
                out[prev.epoch] = prev.key
            return out

    def key_for_generation(self, node_id: str, epoch: int) -> bytes:
        """按代次取密钥。过期或不存在抛 :class:`UnknownKeyGeneration`。"""
        gens = self.keys_for(node_id)
        try:
            return gens[epoch]
        except KeyError as exc:
            raise UnknownKeyGeneration(
                f"节点 {node_id!r} 的第 {epoch} 代密钥不可用"
                f"（可用代次 {sorted(gens)}；上一代只在 "
                f"{self._grace:g}s 宽限期内可用）"
            ) from exc

    def epoch_for(self, node_id: str) -> int:
        return self._require(node_id).epoch

    def device_for(self, node_id: str) -> str:
        return self._require(node_id).device_id

    def knows(self, node_id: str) -> bool:
        with self._lock:
            return node_id in self._current

    def registered(self) -> list[str]:
        with self._lock:
            return sorted(self._current)

    # ------------------------------------------------------------------ 内部

    def _require(self, node_id: str) -> KeyRecord:
        with self._lock:
            try:
                return self._current[node_id]
            except KeyError as exc:
                raise UnknownPeer(
                    f"节点 {node_id!r} 没有登记密钥 —— 未登记的对端不予认证"
                ) from exc

    def _in_grace(self, record: KeyRecord) -> bool:
        if self._grace <= 0:
            return False
        return (time.monotonic() - record.rotated_at) <= self._grace

    # ------------------------------------------------------------------ 便利

    @classmethod
    def random_keys(
        cls, node_ids: list[str], *, length: int = 32, devices: dict[str, str] | None = None
    ) -> "KeyRegistry":
        """给一组节点各生成一把随机密钥。

        **这是给测试与本地演示用的** —— 真实部署里密钥不该由这个模块自己生成，
        而应该由部署方注入（谁持有哪把、怎么轮换，都是部署问题）。
        """
        reg = cls()
        devices = devices or {}
        for nid in node_ids:
            reg.register(nid, secrets.token_bytes(length), device_id=devices.get(nid, ""))
        return reg

    def snapshot(self) -> dict[str, dict]:
        """可审计快照：代次与设备绑定，**不含密钥本身**。"""
        with self._lock:
            return {
                nid: {
                    "epoch": rec.epoch,
                    "device_id": rec.device_id,
                    "previous_epoch": (
                        self._previous[nid].epoch if nid in self._previous else None
                    ),
                }
                for nid, rec in sorted(self._current.items())
            }

    def __len__(self) -> int:
        with self._lock:
            return len(self._current)

    def __repr__(self) -> str:  # pragma: no cover - 排障用
        return f"KeyRegistry({self.registered()})"

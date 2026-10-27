# -*- coding: utf-8 -*-
"""节点密钥登记：让「谁发的」不再只是一个字符串。

## 它补的是威胁模型 3.1

`docs/THREAT-MODEL.md` 第 3.1 条：

> **没有身份认证。** 传输层是明文 TCP，`Objection.source_agent` 就是一个字符串，
> 没有任何东西能确认发送方真是它。
> 攻击：恶意节点用 `source_agent="agent_B"` 发东西。

**注意这一条与「设备身份」不是一回事。**
真正的设备身份要用 DSoftBus 的 `deviceId`，那需要真机；
而**「每个节点有自己的密钥、并且我们只接受登记过的节点」**
是纯软件的事，现在就能做。

## 为什么要按对端分密钥

`SignedTransport` 第一版只接受**一把共享密钥**。那有个致命问题：

    A、B、C 共用一把 key
    ⇒ A 可以签出「我是 B」的消息，C 验签通过

**共享密钥把「认证」退化成了「只要在圈子里就能冒充任何人」。**

按对端分密钥之后：

    A↔B 一把、A↔C 一把、B↔C 一把
    ⇒ A 签不出「我是 B」的消息，除非它还拿到了 B↔C 那把

这是对称密钥能达到的最强形态。**它仍然有固有限制**（见文末），
但比「一把全局密钥」强得多。

## 它挡什么、不挡什么

挡：
  - **未登记的节点**发来的消息（没有它的密钥，验不了）；
  - **冒充**（冒充者没有对方那把密钥，除非密钥已泄露）；
  - **一台被攻陷的节点冒充第三方**（它只有自己那几把）。

不挡：
  - **密钥泄露**：任一对端的密钥泄露，那对之间就不再可信；
  - **密钥分发本身**：本模块只存密钥，怎么安全地把密钥放进来不在范围内；
  - **重放**：与密钥无关，见 `signed.py` 的时间窗与 nonce；
  - **真正的设备身份**：那要 DSoftBus `deviceId`，需要真机。
    **「我们有密钥」不等于「我们是那台设备」** —— 密钥可以在别的机器上用。
"""
from __future__ import annotations

import secrets
import threading

__all__ = ["KeyRegistry", "UnknownPeer"]


class UnknownPeer(KeyError):
    """对端没有登记密钥。**这是一条安全边界，不是普通 KeyError。**"""


class KeyRegistry:
    """节点 ↔ 密钥的登记表。

    用法
    ----
    >>> reg = KeyRegistry()
    >>> reg.register("agent_A", b"a-secret")
    >>> reg.register("agent_B", b"b-secret")
    >>> reg.key_for("agent_A")
    b'a-secret'

    未登记的对端会抛 :class:`UnknownPeer` —— **不返回默认密钥**。
    返回默认密钥等于「没登记的也放行」，那这个类就没有意义了。
    """

    def __init__(self) -> None:
        self._keys: dict[str, bytes] = {}
        self._lock = threading.Lock()

    def register(self, node_id: str, key: bytes) -> None:
        """登记（或覆盖）一个节点的密钥。"""
        if not node_id:
            raise ValueError("node_id 不能为空")
        if not key:
            raise ValueError("key 不能为空")
        with self._lock:
            self._keys[node_id] = bytes(key)

    def unregister(self, node_id: str) -> None:
        """撤销一个节点。撤销后它的消息一律验不过。"""
        with self._lock:
            self._keys.pop(node_id, None)

    def key_for(self, node_id: str) -> bytes:
        """取密钥。**未登记抛 UnknownPeer**，不给默认值。"""
        with self._lock:
            try:
                return self._keys[node_id]
            except KeyError as exc:
                raise UnknownPeer(
                    f"节点 {node_id!r} 没有登记密钥 —— 未登记的对端不予认证"
                ) from exc

    def knows(self, node_id: str) -> bool:
        with self._lock:
            return node_id in self._keys

    def registered(self) -> list[str]:
        with self._lock:
            return sorted(self._keys)

    # ------------------------------------------------------------------ 便利

    @classmethod
    def random_keys(cls, node_ids: list[str], *, length: int = 32) -> "KeyRegistry":
        """给一组节点各生成一把随机密钥。

        **这是给测试与本地演示用的** —— 真实部署里密钥不该由这个模块自己生成，
        而应该由部署方注入（谁持有哪把、怎么轮换，都是部署问题）。
        """
        reg = cls()
        for nid in node_ids:
            reg.register(nid, secrets.token_bytes(length))
        return reg

    def __len__(self) -> int:
        with self._lock:
            return len(self._keys)

    def __repr__(self) -> str:  # pragma: no cover - 排障用
        return f"KeyRegistry({self.registered()})"

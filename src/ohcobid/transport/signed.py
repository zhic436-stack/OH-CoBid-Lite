# -*- coding: utf-8 -*-
"""消息完整性与传输层防重放：HMAC 签名 + 时间窗 + nonce 去重。

## 对应 `docs/safety/THREAT-MODEL.md` 的两条

**3.2 没有消息完整性** —— `hmac` / `signature` / `certificate` 在 `src/` 下零命中。
中间人可以改任意字段：严重度、证据引用、异议归属，改了也没人知道。

**3.3 没有传输层防重放** —— 一条**全新的、格式完全合法**的消息可以被无限次重放。
协议层的状态机只拦得住「已归档的异议」，拦不住「换一条新的合法消息」。

## 为什么做成包装层

与 `ratelimit.py` 同一个理由：`Transport` 是 ABC，只有两个原语，
包一层就能给任何后端加签名，且**不需要动受保护文件**。

## 三个设计决定

**① 签名覆盖「确定性序列化」的全部字节。**
`Message.encode()` 已经有 `sort_keys=True` —— 同一内容必然同一字节串。
所以签名不需要再定义一套规范序，**直接签它**。

**② 复用了已有的 `message_id` 与 `timestamp`，没有给 `Message` 加字段。**
`message_id` 天然唯一 → 就是 nonce；`timestamp` 已经在 → 就是时间窗的依据。
加字段会动 `base.py`（虽然它没被冻结，但改数据结构的连带影响比改包装层大得多）。

**③ 签名放在 `payload["_oc_auth"]` 里，验签前先剥掉。**
这是唯一的妥协：`Message` 没有专门的签名字段。
**这个妥协要写出来** —— 因为「签名放在 payload 里」意味着
payload 的字段集合会被污染，下游如果有 `json_object_match` 之类的严格比较会受影响。
所以 `_oc_auth` 用 `_oc_` 前缀，且本层负责**剥干净**再交给上层。

## 它挡什么、不挡什么

挡：
  - **改内容**（任何字段被改 → 签名对不上）；
  - **重放**（同 `message_id` 第二次到达 → 丢弃；超出时间窗 → 丢弃）；
  - **伪造发送方**（签名用发送方的密钥，冒充者对不上）—— **前提是每对节点有独立密钥**。

不挡：
  - **持有密钥的节点作恶**（它能签任何东西）—— 这是对称密钥的固有限制；
  - **密钥分发本身**（本层只负责「用密钥」，怎么安全地把密钥给对方不在范围内）；
  - **拒绝服务**（签名验证要算 HMAC，洪泛仍能消耗 CPU —— 那是 `ratelimit.py` 的事）；
  - **流量分析**（消息长度与频率仍然可见）。

**第四条尤其要说**：本层与 `ratelimit.py` 是**互补**的，不是替代关系。
"""
from __future__ import annotations

import hashlib
import hmac
import threading
import time
from dataclasses import dataclass, field, replace
from typing import Any

from .base import Message, Transport
from .keys import KeyRegistry, UnknownKeyGeneration, UnknownPeer

__all__ = ["SignedTransport", "SigningStats", "AUTH_KEY"]

#: 承载签名的 payload 键。带 `_oc_` 前缀，便于识别与剥除。
AUTH_KEY = "_oc_auth"


@dataclass
class SigningStats:
    """签名层的可观测状态。**这些数必须能被读出来**。"""

    #: 验签通过并放行的消息数
    verified: int = 0
    #: 签名不对（内容被改，或密钥不对）
    bad_signature: int = 0
    #: 同一个 message_id 第二次到达（重放）
    replayed: int = 0
    #: 时间戳超出允许窗口（太旧）
    stale: int = 0
    #: 时间戳在未来（时钟偏移或伪造）
    from_future: int = 0
    #: 完全没有签名块
    unsigned: int = 0
    #: 发送方不在密钥登记表里（与「签名算错」不是一回事）
    unknown_peer: int = 0
    #: `kid` 指向的代次不存在或已过宽限期（旧消息，或伪造代次）
    bad_kid: int = 0
    #: 签名块里没有 `kid` —— 兼容旧格式，按当前代验证。**这个数长期大于 0 说明有人在绕**
    legacy_kid: int = 0
    #: 用**上一代**密钥验过的消息数（轮换宽限期内在途的那些）
    stale_key_used: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "signed_verified": self.verified,
            "signed_bad_signature": self.bad_signature,
            "signed_replayed": self.replayed,
            "signed_stale": self.stale,
            "signed_from_future": self.from_future,
            "signed_unsigned": self.unsigned,
            "signed_unknown_peer": self.unknown_peer,
            "signed_bad_kid": self.bad_kid,
            "signed_legacy_kid": self.legacy_kid,
            "signed_stale_key_used": self.stale_key_used,
        }

    @property
    def rejected(self) -> int:
        """被拒的总数（不含 verified）。"""
        return (self.bad_signature + self.replayed + self.stale
                + self.from_future + self.unsigned + self.unknown_peer
                + self.bad_kid)


def _canonical(msg: Message) -> bytes:
    """待签名字节串：`Message.encode()` 去掉 `_oc_auth` 之后的内容。

    `encode()` 用 `sort_keys=True`，所以同一内容必然同一字节串 ——
    **这就是不需要另定规范序的原因**。
    """
    if AUTH_KEY not in msg.payload:
        return msg.encode()
    clean = dict(msg.payload)
    clean.pop(AUTH_KEY, None)
    return replace(msg, payload=clean).encode()


def _sign_bytes(key: bytes, raw: bytes) -> str:
    return hmac.new(key, raw, hashlib.sha256).hexdigest()


class SignedTransport(Transport):
    """给任意 Transport 加 HMAC 签名、时间窗与重放去重。

    参数
    ----
    inner
        被包装的传输。
    key
        与**对端共享**的对称密钥（本层不做密钥分发）。
    window_seconds
        允许的时间戳偏差（双向）。超出的算「太旧」或「来自未来」。
    max_seen
        记住多少个已见过的 `message_id`（防重放的内存上界）。
    """

    def __init__(
        self,
        inner: Transport,
        *,
        key: bytes | None = None,
        keys: "KeyRegistry | None" = None,
        window_seconds: float = 30.0,
        max_seen: int = 4096,
    ) -> None:
        """两种模式，二选一：

        **① 单密钥**（`key=`）—— 所有节点共用一把。简单，但有致命弱点：
        A、B、C 共用一把 ⇒ **A 能签出「我是 B」的消息**。
        共享密钥把「认证」退化成了「只要在圈子里就能冒充任何人」。

        **② 密钥登记表**（`keys=KeyRegistry`）—— 按发送方取密钥。
        这是**推荐用法**：A 签不出「我是 B」的消息，除非它还拿到了 B 的那把。

        单密钥模式保留是为了让历史调用与测试不必全改，
        但**新代码应该用 `keys=`**。
        """
        if keys is None:
            if not key:
                raise ValueError("必须提供 key 或 keys 之一")
            if not isinstance(key, (bytes, bytearray)):
                raise ValueError("key 必须是 bytes")
            if not key:
                raise ValueError("key 不能为空")
        if window_seconds <= 0:
            raise ValueError("window_seconds 必须 > 0")
        if max_seen < 1:
            raise ValueError("max_seen 必须 >= 1")
        super().__init__(inner.node_id, require_ack=False)
        self._inner = inner
        self._key = bytes(key) if key else None
        self._keys = keys
        self._window = float(window_seconds)
        self._max_seen = int(max_seen)
        self._seen: dict[str, None] = {}   # 有序字典当 LRU 用
        self._sig_lock = threading.Lock()
        self.signing_stats = SigningStats()
        # 时钟可注入，便于测试「太旧」与「来自未来」两条路径
        self.now = time.time

    # ------------------------------------------------------------------ 密钥

    def _key_for(self, sender: str) -> bytes | None:
        """按发送方取密钥。未登记返回 None（**不抛异常**，由调用方记账）。"""
        if self._keys is not None:
            try:
                return self._keys.key_for(sender)
            except UnknownPeer:
                return None
        return self._key

    def _key_for_generation(self, sender: str, kid: object) -> bytes | None:
        """按 `kid`（代次）取发送方的密钥。取不到返回 None 并记账。

        - `kid` 缺失 → 按**当前代**验证，计 `legacy_kid`（兼容旧签名块）；
        - `kid` 非法 / 代次不存在 / 已过宽限期 → 计 `bad_kid`，拒。
        """
        if self._keys is None:
            return self._key
        try:
            if kid is None:
                with self._sig_lock:
                    self.signing_stats.legacy_kid += 1
                return self._keys.key_for(sender)
            epoch = int(str(kid))
        except UnknownPeer:
            with self._sig_lock:
                self.signing_stats.unknown_peer += 1
            return None
        except (TypeError, ValueError):
            with self._sig_lock:
                self.signing_stats.bad_kid += 1
            return None
        try:
            return self._keys.key_for_generation(sender, epoch)
        except UnknownPeer:
            with self._sig_lock:
                self.signing_stats.unknown_peer += 1
            return None
        except UnknownKeyGeneration:
            with self._sig_lock:
                self.signing_stats.bad_kid += 1
            return None

    # ------------------------------------------------------------------ 出站

    def _wire_put(self, message: Message) -> bool | None:
        """签名后投递。**每次投递都重算签名** —— 重传也不能复用旧签名块。"""
        # **密钥语义必须是「按对端(pairwise)」。** 这一条改过两次，两次都错，
        # 记在这里免得再改回去：
        #
        #   语义 A「一把全局密钥」  —— A 能签出「我是 B」，冒充白送。
        #   语义 B「每节点一把，人人知道」 —— **一样白送**：A 知道 B 的密钥。
        #   语义 C「每对一把 pairwise」 —— A 只知道 A↔B、A↔C 那把；
        #            要冒充 B 去骗 C，需要 B↔C 那把，**它没有**。✓
        #
        # 所以出站查 `key_for(receiver)`、入站查 `key_for(sender)` ——
        # 在 C 语义下这两次查询**解析到同一个密钥**（A 与 B 之间只有一把）。
        #
        # ⚠️ 如果哪天有人把 KeyRegistry 改成「每节点一把」，
        # 这两次查询就会解析到**不同的**密钥，签名永远验不过 ——
        # 而且只在真的把两个 transport 连起来时才暴露（单元测试里常两边同 key）。
        # `tests/test_secure_transport_wiring.py` 就是为这个盲区写的。
        send_key = self._key_for(message.receiver) if self._keys is not None else self._key
        if send_key is None:
            raise UnknownPeer(
                f"没有登记接收方 {message.receiver!r} 的密钥，无法签名投递"
            )
        sig = _sign_bytes(send_key, _canonical(message))
        auth: dict[str, Any] = {"sig": sig, "alg": "hmac-sha256"}
        if self._keys is not None:
            # **代次随签名走**：接收方据此选择用哪一代密钥验证，
            # 轮换期间新旧两代因此能同时被正确验证（而不是「谁先换谁输」）。
            auth["kid"] = str(self._keys.epoch_for(message.receiver))
        payload = dict(message.payload)
        payload[AUTH_KEY] = auth
        return self._inner._wire_put(replace(message, payload=payload))

    # ------------------------------------------------------------------ 入站

    def _wire_get(self, timeout: float | None) -> Message | None:
        """取一条消息；不合格的丢弃并**继续取**，不把空档当超时返回给上层。"""
        deadline = None if timeout is None else time.monotonic() + timeout
        while True:
            remaining = None if deadline is None else max(0.0, deadline - time.monotonic())
            if remaining is not None and remaining <= 0:
                return None
            raw = self._inner._wire_get(remaining)
            if raw is None:
                return None
            verified = self._verify(raw)
            if verified is not None:
                return verified
            # 不合格：记账后继续取（和 ratelimit.py 同一个理由 ——
            # 返回 None 会被上层读成「超时/没有消息」，而实际是「有消息但被拒了」）

    def _verify(self, msg: Message) -> Message | None:
        """验签 + 时间窗 + 重放。通过返回**剥掉签名块**的消息，否则返回 None。"""
        now = self.now()

        # ① 时间窗（先查，最便宜）
        skew = now - msg.timestamp
        if abs(skew) > self._window:
            with self._sig_lock:
                if skew > 0:
                    self.signing_stats.stale += 1
                else:
                    self.signing_stats.from_future += 1
            return None

        # ② 有没有签名块
        auth = msg.payload.get(AUTH_KEY) if isinstance(msg.payload, dict) else None
        if not isinstance(auth, dict) or not auth.get("sig"):
            with self._sig_lock:
                self.signing_stats.unsigned += 1
            return None

        # ③ 验签（**用剥掉 _oc_auth 的规范串**，与出站时一致）
        #
        # **密钥轮换**：签名块里带 `kid`（代次号）。接收方按代次取密钥 ——
        # 这样轮换期间「发送方用旧钥签发、接收方已换新钥」的在途消息仍能验证，
        # 而宽限期一过，旧代的密钥就不再被接受（`KeyRegistry.keys_for` 负责这一点）。
        if self._keys is not None:
            recv_key = self._key_for_generation(msg.sender, auth.get("kid"))
        else:
            recv_key = self._key
        if recv_key is None:
            return None
        expected = _sign_bytes(recv_key, _canonical(msg))
        if not hmac.compare_digest(str(auth["sig"]), expected):
            with self._sig_lock:
                self.signing_stats.bad_signature += 1
            return None

        # 验过了，但如果用的是**上一代**密钥，要记下来 ——
        # 轮换期间这是正常的（在途消息）；长期持续说明有一方没在轮换。
        stale_generation = False
        if self._keys is not None and auth.get("kid") is not None:
            try:
                used_epoch = int(str(auth["kid"]))
                stale_generation = used_epoch != self._keys.epoch_for(msg.sender)
            except (TypeError, ValueError, UnknownPeer):
                stale_generation = False

        # ④ 重放：同 message_id 只认第一次
        with self._sig_lock:
            if msg.message_id in self._seen:
                self.signing_stats.replayed += 1
                return None
            self._seen[msg.message_id] = None
            # LRU 上界：超了就丢最早的一条
            while len(self._seen) > self._max_seen:
                self._seen.pop(next(iter(self._seen)))
            self.signing_stats.verified += 1
            if stale_generation:
                self.signing_stats.stale_key_used += 1

        clean = dict(msg.payload)
        clean.pop(AUTH_KEY, None)
        return replace(msg, payload=clean)

    # ------------------------------------------------------------------ 生命周期

    def start(self) -> None:
        """启动。

        与 `RatelineTransport` 同一理由：**有意不调用 `self._inner.start()`** ——
        那会起一个接收线程把消息抽进 `inner._inbox`，包装层就永远读不到。
        """
        self._running = True

    def stop(self) -> None:
        self._running = False
        self._inner.stop()

    @property
    def inner(self) -> Transport:
        return self._inner

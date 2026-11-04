"""VDR：Verifiable Disagreement Resolution（可验证分歧闭环机制）。

范式定位（这是本模块与主流多 Agent 协作的区别）
------------------------------------------------
* **共识驱动**：多个 Agent → 投票 → 多数意见 → 输出。它问的是「大家为什么同意」。
* **冲突驱动（本项目走这条）**：多个 Agent → 提出方案 → 寻找冲突 → 验证冲突 →
  解决冲突 → 收敛。它问的是「反对的人能不能证明自己」。

**目标不是让所有 Agent 达成共识。** 核心目标是：

    不要求观点一致，只要求关键有效反对被验证并闭环解决。

三条边界（写死，别越界）
------------------------
1. 本模块是**纯逻辑**：不读文件、不发网络、不调用任何 LLM、不 import 任务注册表。
2. **不修改** `protocol/cross_check.py` / `protocol/locking.py` / `baselines/cobid.py`，
   只 import 它们已有的语义（`CheckStatus` / `CrossCheckResult` / `FatalErrorKind`）。
   既有臂 `G3_ohcobid_full` 的行为**逐字节不变**。
3. 只处理**可验证分歧**：无法指回证据的反对（`DISPUTED`）被记录但**不阻断**——
   这正是「只接受能指回证据的异议」这条既有原则的落地。

与 G3 的关系
------------
G3（冻结，不动）：Bid → Score → Cross-check（一次）→ Lock
VDR（新，独立）：Bid → Score → Cross-check → [分歧闭环] → Lock

实测动机（`results/phase2A_baseline_v1/summary.json`）：G3 的
`error_rate=0.0667` 而 `undetected_error_rate=0.0000`——**检出 100%、解决 0%**。
G3 现在会"发现错误 → 标记 disputed → 照样锁定"。VDR 要补的就是这一环。
"""

from __future__ import annotations

import threading
import hashlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from .cross_check import CheckStatus, CheckOutcome, FatalErrorKind, cross_check, evaluate_answer
from .authorization import ObjectionPolicy, UnauthorizedObjection
from .deadline import Deadline, DeadlineExceeded
from .evidence import issue_evidence, verify_evidence
from .unreachable import F5_UNREACHABLE, is_unreachable_error

#: 阻断阈值：有效反对的权重达到它才允许阻断 Lock。
BLOCKING_THRESHOLD = 0.6

#: 硬上限——不是可调参数，是终止性证明的一部分。
MAX_ROUNDS = 2
RESOLUTION_BUDGET = 1


class ObjectionStatus:
    """一条异议的生命周期状态（单向、不可回退）。"""

    OPEN = "OPEN"
    VERIFYING = "VERIFYING"
    VALIDATED = "VALIDATED"
    REJECTED = "REJECTED"
    RESOLVED = "RESOLVED"
    ARCHIVED = "ARCHIVED"
    #: **暂缓**：证据不足以判断，但潜在影响严重 —— **锁不上，等人补证据或人工复核**。
    #:
    #: 外部评审第 3 条：原来 `DISPUTED`（不可验证）只记录不阻断，
    #: 对「严重但说不清」的反对过于激进。`SUSPENDED` 是第三档。
    #:
    #: **与 ARCHIVED 的区别**：`ARCHIVED` 是「退出阻断」，`SUSPENDED` 是「仍然阻断」。
    #: **与 RESOLVED 的区别**：`RESOLVED` 是「真解决了」。
    #:
    #: 两条硬约束（写进迁移表）：
    #:   · `SUSPENDED` **不能**迁到 `ARCHIVED` —— 不许用「归档」绕过阻断；
    #:   · `SUSPENDED` **只能**回到 `VERIFYING`（补充证据后重新验证）。
    SUSPENDED = "SUSPENDED"


#: F1–F4 的严重度规则表（规则判定，**不花模型调用**）。
#: F3（对端在但执行失败）不是"答案错"，严重度低、不足以阻断 Lock —— 这合理，
#: 因为我们知道它没答案。
#:
#: **但 F5（对端完全联系不上）必须阻断。** 两者不是一个「严重程度」问题，
#: 而是**信息完整性**问题：F5 时我们根本不知道自己错过了什么异议。
#: 2026-10-25 修正：F3 的定义里原本含「通信失败」，那是 F5 的语义，被错并进来了。
class ExitReason:
    """异议「退出阻断状态」的五种原因（评审 09）。

    这个类存在的理由：**「不再阻断」不等于「问题已解决」**。
    归档（`ARCHIVED`）既可能是「证据被推翻」，也可能是「超预算放弃」，
    还有可能是「人工接受风险」——三者的业务含义完全不同，审计记录必须分开。

    `is_resolved` 仍然把 `ARCHIVED` 算作已解决（保持既有实验语义不变），
    但新增的 `is_genuinely_resolved` 只认 `RESOLVED`，且要求 `exit_reason` 不为空。
    """

    RESOLVED = "resolved"                    # 原 Agent 修正且再验证通过
    EVIDENCE_REJECTED = "evidence_rejected"  # 异议的证据不成立，被驳回
    UNVERIFIABLE = "unverifiable"            # 无法验证（校验器自身坏了 / 证据过期）
    BUDGET_EXHAUSTED = "budget_exhausted"    # 修正预算耗尽，放弃
    RISK_ACCEPTED = "risk_accepted"          # 人工接受风险
    #: 修正被尝试了，但**没拿出更好的答案**（`revise` 返回 None）
    #: 或拿出的答案**再验证仍不通过**。
    #:
    #: 为什么与 `BUDGET_EXHAUSTED` 分开：前者是「没预算了」，后者是「花了预算没成」。
    #: 两者对审计的含义不同 —— 一个说明该加预算，一个说明该换方案。
    REVISION_FAILED = "revision_failed"


class IllegalTransition(RuntimeError):
    """非法的异议状态迁移——出现即意味着审计链断了，必须立刻炸出来。"""


#: 只允许这些迁移，其余一律 `IllegalTransition`：
#:   OPEN → VERIFYING → VALIDATED → RESOLVED → ARCHIVED
#:                    ↘ REJECTED  → ARCHIVED
#:                    ↘ ARCHIVED（修正失败，直接归档）
#: 明确禁止：ARCHIVED → OPEN（不得复活）、OPEN → RESOLVED（跳过验证等于没有证据）。
LEGAL_TRANSITIONS: dict[str, frozenset[str]] = {
    ObjectionStatus.OPEN: frozenset({ObjectionStatus.VERIFYING}),
    ObjectionStatus.VERIFYING: frozenset({
        ObjectionStatus.VALIDATED,
        ObjectionStatus.REJECTED,
        ObjectionStatus.SUSPENDED,          # 验证不了但严重度高 -> 暂缓
    }),
    ObjectionStatus.VALIDATED: frozenset({ObjectionStatus.RESOLVED, ObjectionStatus.ARCHIVED}),
    ObjectionStatus.REJECTED: frozenset({ObjectionStatus.ARCHIVED}),
    ObjectionStatus.RESOLVED: frozenset({ObjectionStatus.ARCHIVED}),
    #: **`SUSPENDED` 只能回到 `VERIFYING`** —— 补充证据后重新验证。
    #:
    #: 刻意**不允许** `SUSPENDED → ARCHIVED`：
    #: 那样就能用「归档」绕过暂缓，等于第三档白加。
    #: 也不允许 `SUSPENDED → VALIDATED`：跳过验证等于没有证据（与 OPEN → RESOLVED 同理）。
    ObjectionStatus.SUSPENDED: frozenset({ObjectionStatus.VERIFYING}),
    ObjectionStatus.ARCHIVED: frozenset(),
}


SEVERITY_BY_KIND: dict[str, float] = {
    FatalErrorKind.F2_EMPTY: 1.0,
    FatalErrorKind.F1_SCHEMA: 0.9,
    FatalErrorKind.F4_VERIFIABLE: 0.8,
    FatalErrorKind.F3_EXECUTION: 0.3,
    #: 对端不可达 —— 与 F2（空回答）同级。
    #: 区别不是「严重程度」，是「信息完整性」：F5 时我们根本不知道自己错过了什么异议。
    F5_UNREACHABLE: 1.0,
}
DEFAULT_SEVERITY = 0.5


def severity_of(kind: str | None) -> float:
    """把可验证错误类型映射成严重度。"""
    return SEVERITY_BY_KIND.get(kind or "", DEFAULT_SEVERITY)


def _objection_id(task_id: str, source: str, target: str, category: str, claim: str) -> str:
    """按内容哈希生成异议 ID —— 同一条异议因此天然去重、不可重复开。"""
    raw = "|".join((task_id, source, target, category, claim))
    return "O" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]


@dataclass
class Objection:
    """一条结构化的、可审计的异议。"""

    objection_id: str
    task_id: str
    source_agent: str
    target_agent: str
    round: int
    category: str
    claim: str
    severity: float
    verification_method: str
    evidence_ref: str
    status: str = ObjectionStatus.OPEN
    history: list[str] = field(default_factory=list)
    #: 退出阻断状态的原因（见 :class:`ExitReason`）。空串表示尚未退出。
    exit_reason: str = ""
    #: 本异议**取代**了哪一条已归档的异议（见 :func:`reopen_as_new`）。
    #: 空串表示它是独立产生的，不是任何归档的后继。
    supersedes: str = ""
    #: **可重算的证据证书**（见 `protocol/evidence.py`）。
    #:
    #: 2026-10-28 之前，异议只带 `evidence_ref` 一个字符串 —— 那只能说明
    #: 「它写了一个东西」，不能说明证据真实、可读、有效、与本任务相关
    #: （`docs/safety/THREAT-MODEL.md` §3.7 自己承认过这一点）。
    #: 现在每条异议附一张证书：任务 / 答案摘要 / 规则身份与版本 / 结论 / 产出者，
    #: 任何第三方拿它 + 本地的规则就能**重算出同一个结论**。
    #: `None` 表示这条异议是旧格式（例如 F5 由传输层注入，走的是另一条判定路径）。
    evidence_cert: dict[str, Any] | None = None

    #: **迁移锁**（2026-10-30 加，外部评审第 11 条）。
    #:
    #: 没有它的时候，`transition()` 的「读 status → 查合法表 → 写 status」
    #: 三步不是原子的。两个线程做**互斥**迁移（`VALIDATED` 与 `REJECTED`）
    #: 时，可能**都通过检查再各自写**，于是 `history` 里同时出现两个互斥终态。
    #:
    #: 实测：`sys.setswitchinterval(1e-6)` 下 3,000 轮出现 **146 次**静默损坏（4.9%）。
    #:
    #: **这是唯一加锁的地方，而且没有改任何迁移规则** ——
    #: 只是让「原来就该原子」的三步真的原子。
    #:
    #: `repr=False, compare=False`：锁不参与相等性与打印，
    #: 否则同一内容的两条异议会因为「不是同一把锁」而不相等。
    _lock: threading.Lock = field(
        default_factory=threading.Lock, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        """把**初始状态**也写进 `history`。

        为什么：`status` 默认 `OPEN`，而 `history` 默认空 —— 于是
        「构造出来的那一刻」在审计链里是**看不见的**。
        之前靠两处手工补丁（`run_vdr` 里 `obj.history.append(OPEN)`）兜住，
        但只要有人从别的路径构造异议（比如测试、或将来的新入口），
        历史就会从中间开始。**审计链不能依赖调用者记得补第一格。**

        改在构造函数里种下第一格之后，那两处补丁也一并删掉 ——
        否则会变成两条 `OPEN`（重复）。
        """
        if not self.history:
            self.history.append(self.status)

    def transition(self, status: str, *, exit_reason: str | None = None) -> None:
        """状态迁移并留痕（history 就是给评委看的生命周期证据）。

        只允许 `LEGAL_TRANSITIONS` 里的迁移；同状态重复调用是幂等空操作。
        非法迁移直接抛 `IllegalTransition`——**审计链断了要立刻可见**，不能悄悄改状态。

        :param exit_reason: 迁移到终态（`RESOLVED` / `REJECTED` / `ARCHIVED`）时的原因，
            取值见 :class:`ExitReason`。**进终态却不给原因**，`is_genuinely_resolved`
            就会返回假 —— 这是刻意的：审计记录必须能说明「为什么退出阻断」。
        """
        # **整段临界区**：读 status、查表、写 status、追加 history —— 一步不能少。
        #
        # 只锁「写」是不够的：两个线程都读到旧的 `VERIFYING`、都查到合法，
        # 再各自写，仍然会双写。**必须从读到写整段原子。**
        with self._lock:
            if status == self.status:
                return
            allowed = LEGAL_TRANSITIONS.get(self.status, frozenset())
            if status not in allowed:
                raise IllegalTransition(
                    "非法状态迁移 {0} → {1}（异议 {2}）".format(
                        self.status, status, self.objection_id
                    )
                )
            self.status = status
            self.history.append(status)
            if exit_reason is not None:
                self.exit_reason = exit_reason

    @property
    def is_resolved(self) -> bool:
        """**保持原语义不变**：`RESOLVED` 与 `ARCHIVED` 都算「已解决」。

        ⚠️ 这个定义被评审第 09 条质疑：`ARCHIVED` 可能只是「超预算放弃」。
        为不改动既有实验的判定语义，保留它；需要严格语义请用
        :attr:`is_genuinely_resolved`。
        """
        return self.status in (ObjectionStatus.RESOLVED, ObjectionStatus.ARCHIVED)

    @property
    def is_genuinely_resolved(self) -> bool:
        """**严格版**：曾经走到 `RESOLVED`，**且原因写明是「修正通过」**。

        ⚠️ 2026-10-28 修正了两个缺陷（原实现是 `status == RESOLVED and bool(exit_reason)`）：

        1. **它永远返回 False。** 状态机里 `RESOLVED` 之后必然 `ARCHIVED`
           （`LEGAL_TRANSITIONS[RESOLVED] = {ARCHIVED}`），生成最终记录时
           `status` 已经是 `ARCHIVED` —— 于是这个属性在完整生命周期结束后**恒为假**。
        2. **它分不清「改好了」与「超预算放弃」。** 只看 `exit_reason` 非空，
           而 `RISK_ACCEPTED` / `BUDGET_EXHAUSTED` 也是非空。

        改为看历史 + 具体原因：**穿过 `RESOLVED` 且原因就是 `RESOLVED`**。
        这样 `ARCHIVED` 既可能是解决后的归档（真），也可能是放弃（假），不再混同。
        """
        return (
            ObjectionStatus.RESOLVED in self.history
            and self.exit_reason == ExitReason.RESOLVED
        )

    def to_payload(self) -> dict[str, Any]:
        return {
            "objection_id": self.objection_id,
            "task_id": self.task_id,
            "source_agent": self.source_agent,
            "target_agent": self.target_agent,
            "round": self.round,
            "category": self.category,
            "claim": self.claim,
            "severity": round(self.severity, 4),
            "verification_method": self.verification_method,
            "evidence_ref": self.evidence_ref,
            "status": self.status,
            "history": list(self.history),
            "exit_reason": self.exit_reason,
            "supersedes": self.supersedes,
            "evidence_cert": self.evidence_cert,
        }


def effective_weight(
    objection: Objection,
    reliability: float = 1.0,
    domain_match: float = 1.0,
) -> float:
    """`effective_weight = severity × reliability × domain_match`。

    ⚠️ 在**任务隔离协议**下（本项目主实验口径）`reliability` 恒为 1.0，
    因此它退化为 `severity × domain_match`——**报告里必须这么写**，
    不能假装跨任务可靠性对主臂结果有贡献（跨任务累积只属于 G4_reliability 扩展臂）。
    """
    return objection.severity * reliability * domain_match


def is_blocking(
    objection: Objection,
    threshold: float = BLOCKING_THRESHOLD,
    reliability: float = 1.0,
    domain_match: float = 1.0,
) -> bool:
    """只有「已验证 + 权重够高」的异议才阻断 Lock。

    **例外（F5 不可达）**：`severity × reliability × domain_match` 的加权对
    「对端根本联系不上」是**语义错误** —— 那不是「对方懂不懂这个领域」的问题，
    而是「我们有没有问到对方」。所以 F5 **绕开加权，无条件阻断**。
    """
    if objection.status != ObjectionStatus.VALIDATED:
        return False
    if objection.category == F5_UNREACHABLE:
        # 基础设施故障不因 domain_match < 1 而减轻
        return True
    return effective_weight(objection, reliability, domain_match) >= threshold


def blocks_lock(
    objection: Objection,
    threshold: float = BLOCKING_THRESHOLD,
    reliability: float = 1.0,
    domain_match: float = 1.0,
) -> bool:
    """**Lock 的唯一门槛**：这条异议是否构成一票否决。

    与 :func:`is_blocking` 的分工（两者不能互相替代）
    -------------------------------------------------
    * ``is_blocking`` 回答的是「**此刻**它是否处于阻断态」——只看当前 `status == VALIDATED`。
      适合展示「现在挂着几条」。
    * ``blocks_lock`` 回答的是「**它有没有被真正解决**」——看**历史**，不看当前状态。

    为什么必须有后者（2026-10-28 修复的缺陷）
    ----------------------------------------
    原来 `run_vdr` 用 `is_blocking` 算 `pending`，于是：

        异议 VALIDATED（权重 0.8 > 阈值 0.6，挡住 Lock）
          → 修正失败 / 复验不通过 → `transition(ARCHIVED)`
          → 此刻 status 不再是 VALIDATED → `is_blocking` 返回 False
          → `pending` 为空 → **`lock_allowed = True`**

    **「放弃」被当成了「解决」。** 这直接否掉了本项目的核心主张
    「有未解决的有效异议就锁不上」——因为只要修正失败一次就自动放行了。

    判定
    ----
    1. 历史里**从来没有** `VALIDATED` ⇒ 不构成否决（无法验证的反对不算数，这是既有原则）；
    2. 已经 `is_genuinely_resolved` ⇒ 不构成否决（真解决了）；
    3. F5（对端不可达）⇒ **无条件否决**，与 :func:`is_blocking` 的例外一致；
    4. 其余 ⇒ 权重达阈值才否决（与 :func:`is_blocking` 同一条权重规则）。

    **注意 3、4 用的是「权重」，不是「当前状态」** —— 所以一条 VALIDATED 后被归档的
    高权重异议，会继续挡住 Lock，直到它真的被解决。
    """
    # **顺序很重要：先看「真解决了」，再看「暂缓过」。**
    #
    # 如果先查 SUSPENDED，就会出现一个坏结果：
    # 一条暂缓的异议后来补充证据、真解决了（`SUSPENDED → VERIFYING → VALIDATED → RESOLVED`），
    # 却永远挡着 —— 因为 history 里永远留有 SUSPENDED。
    # **那等于「暂缓即永久封死」，与「补充证据后能进正常验证流程」矛盾。**
    #
    # 正确语义：
    #   · 暂缓过 + **真解决** -> 放行；
    #   · 暂缓过 + 没解决（含归档放弃） -> **继续挡**。
    # 后者由下面的 SUSPENDED 分支兜住。
    if objection.is_genuinely_resolved:
        return False

    # **暂缓 = 无条件阻断**（外部评审第 3 条）。
    #
    # 为什么不用权重判定：`SUSPENDED` 的前提就是「我们算不出它的权重是否可信」——
    # 拿一个说不清的严重度去比阈值，等于假装能判。
    # **判不了的时候，方向应该是「先别锁」，不是「先锁了再说」。**
    #
    # 它**不能**被 `ARCHIVED` 绕过：迁移表里 `SUSPENDED -> ARCHIVED` 是非法的；
    # 也不被预算耗尽绕过（`BUDGET_EXHAUSTED` 不满足 `is_genuinely_resolved`）。
    if ObjectionStatus.SUSPENDED in objection.history:
        return True

    if ObjectionStatus.VALIDATED not in objection.history:
        return False
    if objection.category == F5_UNREACHABLE:
        return True
    return effective_weight(objection, reliability, domain_match) >= threshold


@dataclass
class VDRRecord:
    """一次 VDR 的完整可审计记录。

    用户明确要求留齐四样：**原方案 / 异议 / 修正 / 再验证结果**。
    """

    task_id: str
    proposer: str
    original_answer: Any
    objections: tuple[Objection, ...]
    revision: Any = None
    revision_by: str | None = None
    revalidation: dict[str, Any] | None = None
    rounds: int = 0
    resolution_attempts: int = 0
    lock_allowed: bool = True
    unresolved_at_lock: int = 0
    disputed: int = 0
    #: 证据不可重算而被驳回的异议说明（每条写清哪一道检查没过）。
    #: 有了它，「证据不成立」才是可看见的结果，而不是静默少一条异议。
    evidence_rejected: tuple[str, ...] = ()
    #: 未获授权的异议（谁想对哪个任务提异议被拒）。
    #: 有了它，「权限」才是**可看见的结果**，而不是一句「我们检查了」。
    unauthorized: tuple[str, ...] = ()
    #: 是否因**硬截止**而停止（§3.6）。True 表示「我们没等完」，不是「我们问过了」。
    deadline_exceeded: bool = False

    # 计数一律看 **history**，不能看当前 status：
    # 异议是单向状态机，RESOLVED 之后会被 ARCHIVED（终态），
    # 若按 status 计数，"已解决"会永远统计成 0——demo 第二版踩过这个坑。

    @property
    def resolved_count(self) -> int:
        """曾经走到 RESOLVED 的异议数（不论它现在是否已归档）。"""
        return sum(1 for o in self.objections if ObjectionStatus.RESOLVED in o.history)

    @property
    def validated_count(self) -> int:
        """曾经被验证成立的异议数。"""
        return sum(1 for o in self.objections if ObjectionStatus.VALIDATED in o.history)

    @property
    def detected_count(self) -> int:
        """被检出（已验证为真）的异议数——即「发现了几个真问题」。"""
        return self.validated_count

    @property
    def detected_and_resolved_rate(self) -> float | None:
        """**主指标**：被检出的有效异议里，最终有多少被解决。

        没有任何有效异议时返回 `None`（该 run 不计入平均）——
        否则"0 个异议"会被算成 100% 或 0%，两种都是错的。
        """
        d = self.detected_count
        if d == 0:
            return None
        return self.resolved_count / d

    def to_payload(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "proposer": self.proposer,
            "original_answer": self.original_answer,
            "objections": [o.to_payload() for o in self.objections],
            "revision": self.revision,
            "revision_by": self.revision_by,
            "revalidation": self.revalidation,
            "rounds": self.rounds,
            "resolution_attempts": self.resolution_attempts,
            "lock_allowed": self.lock_allowed,
            "unresolved_at_lock": self.unresolved_at_lock,
            "disputed": self.disputed,
            "evidence_rejected": list(self.evidence_rejected),
            "unauthorized": list(self.unauthorized),
            "deadline_exceeded": self.deadline_exceeded,
            "detected_count": self.detected_count,
            "resolved_count": self.resolved_count,
            "detected_and_resolved_rate": self.detected_and_resolved_rate,
        }


Reviser = Callable[[Objection, Any], Any]


def run_vdr(
    task_id: str,
    proposer: str,
    original_answer: Any,
    checkers: Sequence[str],
    validator: Callable[[Any], CheckOutcome],
    revise: Reviser | None = None,
    *,
    reviser_id: str | None = None,
    threshold: float = BLOCKING_THRESHOLD,
    max_rounds: int = MAX_ROUNDS,
    resolution_budget: int = RESOLUTION_BUDGET,
    reliability: float = 1.0,
    domain_match: float = 1.0,
    execution_error: str | None = None,
    deadline_seconds: float | None = None,
) -> VDRRecord:
    """跑一次「可验证分歧闭环」。

    终止性（有界，不是"跑跑看"）：
      1. `round` 严格递增且 `max_rounds` 是硬上限；
      2. 异议 ID 由内容哈希决定，已归档的 ID **不可再次 OPEN**（集合单调增长）；
      3. 每次 Resolution 消耗一个 `resolution_budget` 单位。
      → 循环次数 ≤ min(max_rounds, resolution_budget + 1)。无死循环可能。
    """
    if max_rounds < 1:
        raise ValueError("max_rounds 必须 >= 1")
    if resolution_budget < 0:
        raise ValueError("resolution_budget 必须 >= 0")

    objections: dict[str, Objection] = {}
    archived: set[str] = set()
    answer = original_answer
    revision: Any = None
    revision_by: str | None = None
    revalidation: dict[str, Any] | None = None
    rounds = 0
    attempts = 0
    disputed = 0
    trace_evidence_rejected: list[str] = []
    trace_unauthorized: list[str] = []
    # **谁有权对本任务提异议** —— 见 `protocol/authorization.py`。
    # 以前这条规则只体现在「异议恰好是从 checkers 里构造的」，模型本身没写下来。
    authz = ObjectionPolicy.for_task(task_id, proposer, list(checkers))
    # **硬截止（§3.6）**：过了就按「不可达」处理，不按「没有异议」处理。
    # `None` 表示不设上限 —— 历史行为一个字节不变。
    deadline = Deadline(deadline_seconds)
    deadline_exceeded = False

    # ---- 0) 对端不可达 → 先注入一条 F5 阻断性异议 ----
    # 为什么必须在这里：`evaluate_answer` 只跑 validator，**不接收执行错误**，
    # 所以「对端联系不上」这件事根本进不了下面的 checkers 循环。
    # 不显式注入，F5 的严重度就永远用不上，网络故障会被静默当成「没有异议」。
    if execution_error is not None and is_unreachable_error(execution_error):
        f5_oid = _objection_id(
            task_id, "transport", proposer, F5_UNREACHABLE, execution_error
        )
        f5 = Objection(
            objection_id=f5_oid,
            task_id=task_id,
            source_agent="transport",
            target_agent=proposer,
            round=1,
            category=F5_UNREACHABLE,
            claim=execution_error,
            severity=severity_of(F5_UNREACHABLE),
            verification_method="rule:unreachable",
            evidence_ref=execution_error,
        )
        # **合成来源也要过授权**：`transport` 只被允许用于 F5。
        # 不检查的话，「传输层」会变成一个万能提异议入口。
        try:
            authz.check(f5.task_id, f5.source_agent, f5.category)
        except UnauthorizedObjection as exc:
            trace_unauthorized.append(f"F5 异议未获授权：{exc}")
        else:
            f5.transition(ObjectionStatus.VERIFYING)
            f5.transition(ObjectionStatus.VALIDATED)
            objections[f5_oid] = f5

    while rounds < max_rounds:
        rounds += 1

        # ---- 1) 发现 + 验证分歧（规则驱动，0 次模型调用） ----
        for checker in checkers:
            outcome = evaluate_answer(answer, validator)
            result = cross_check(checker, proposer, outcome)
            if result.status == CheckStatus.PASS:
                continue
            if result.status == CheckStatus.DISPUTED:
                # **不可验证的反对：分两档**（外部评审第 3 条）。
                #
                # 原来一律「记录但不阻断」—— 对「严重但说不清」的反对过于激进。
                # 现在：
                #   · **低严重度** -> 只记录（"我觉得不好"仍然不算数，保持原语义）；
                #   · **高严重度** -> 造一条 `SUSPENDED` 异议，**锁不上**，
                #     等人补证据（补了就能 `SUSPENDED -> VERIFYING` 重新走正常验证）。
                #
                # 严重度用 `severity_of(kind)` —— 与可验证异议**同一个映射**，
                # 不另立一套标准。
                sev = severity_of(result.evidence)
                if sev >= threshold:
                    d_oid = _objection_id(
                        task_id, checker, proposer, result.evidence or "",
                        result.objection or "",
                    )
                    if d_oid in archived:
                        continue
                    d_obj = Objection(
                        objection_id=d_oid,
                        task_id=task_id,
                        source_agent=checker,
                        target_agent=proposer,
                        round=rounds,
                        category=result.evidence or "unverifiable",
                        claim=result.objection or "无法用明确规则判定",
                        severity=sev,
                        verification_method="rule:suspended",
                        evidence_ref=result.evidence or "unverifiable",
                    )
                    try:
                        authz.check(d_obj.task_id, d_obj.source_agent, d_obj.category)
                    except UnauthorizedObjection as exc:
                        trace_unauthorized.append(f"暂缓异议 {d_oid} 未获授权：{exc}")
                        continue
                    d_obj.transition(ObjectionStatus.VERIFYING)
                    d_obj.transition(ObjectionStatus.SUSPENDED)
                    objections[d_oid] = d_obj
                    continue
                # 低严重度：保持原语义 —— 记录但不阻断
                disputed += 1
                continue
            oid = _objection_id(
                task_id, checker, proposer, result.evidence or "", result.objection or ""
            )
            if oid in archived:
                continue  # 已归档的异议不允许重开
            obj = Objection(
                objection_id=oid,
                task_id=task_id,
                source_agent=checker,
                target_agent=proposer,
                round=rounds,
                category=result.evidence or "unknown",
                claim=result.objection or "结果不符合验证规则",
                severity=severity_of(result.evidence),
                verification_method="rule:validator",
                evidence_ref=result.evidence or "unknown",
            )
            # **授权先于验证**：无权对任务提异议的来源，连 VERIFYING 都不该进。
            try:
                authz.check(obj.task_id, obj.source_agent, obj.category)
            except UnauthorizedObjection as exc:
                trace_unauthorized.append(f"异议 {oid} 未获授权：{exc}")
                continue
            obj.transition(ObjectionStatus.VERIFYING)
            # **验证依据不再是「异议由 validator 产出所以成立」** ——
            # 那只是「我们刚刚跑过它」，不构成一条**能被别人重算**的证据。
            # 2026-10-28 起：签发一张证书，再**重算**一遍它；重算不过就不算成立。
            #
            # 见 `protocol/evidence.py` 的 `issue_evidence` / `verify_evidence`。
            cert = issue_evidence(
                task_id=task_id,
                answer=answer,
                outcome=outcome,
                validator=validator,
                producer=checker,
            )
            obj.evidence_cert = cert.to_payload()
            check = verify_evidence(
                cert,
                answer=answer,
                validator=validator,
                task_id=task_id,
                allowed_producers=frozenset(checkers),
            )
            if check.ok:
                obj.transition(ObjectionStatus.VALIDATED)
            else:
                # 证据重算不上 ⇒ 这条异议**不成立**，按被驳回处理。
                # 它因此也不会阻断 Lock（`blocks_lock` 要求历史里有 VALIDATED）。
                obj.transition(
                    ObjectionStatus.REJECTED,
                    exit_reason=ExitReason.EVIDENCE_REJECTED,
                )
                trace_evidence_rejected.append(
                    f"异议 {oid} 的证据不可重算，已驳回：{check.summary()}"
                )
            objections[oid] = obj

        # ---- 2) 阻断判定（Lock 的唯一门槛） ----
        blockers = [
            o for o in objections.values() if is_blocking(o, threshold, reliability, domain_match)
        ]
        if not blockers:
            break

        # ---- 3) 解决（Resolution）：只在确有阻断性异议时才花预算 ----
        if attempts >= resolution_budget or revise is None:
            break

        # **硬截止（§3.6）**：`revise` 是唯一会真的等的地方（它可能调模型）。
        # 过了截止就不再等 —— 而且**按不可达处理**：注入一条 F5，锁不上。
        #
        # 为什么不「直接 break」：break 之后那些阻断性异议**仍然 VALIDATED**，
        # 所以锁本来就锁不上。下面这一步是为了让记录里**写得清为什么停**：
        # 「我们不知道对端会说什么」与「我们问过了、它没意见」是两件事。
        def _stop_for_deadline(exc: Exception) -> None:
            """把「等太久」写成一条**成立的 F5 异议**，然后停。

            为什么不只是 break：break 之后阻断性异议仍然 VALIDATED（锁本来就锁不上），
            但记录里会**说不清为什么停**。「我们没等到」与「问过了它没意见」
            是两件事，必须可区分。
            """
            nonlocal deadline_exceeded
            deadline_exceeded = True
            d_oid = _objection_id(task_id, "transport", proposer, F5_UNREACHABLE, str(exc))
            if d_oid in objections:
                return
            d = Objection(
                objection_id=d_oid,
                task_id=task_id,
                source_agent="transport",
                target_agent=proposer,
                round=rounds,
                category=F5_UNREACHABLE,
                claim=str(exc),
                severity=severity_of(F5_UNREACHABLE),
                verification_method="rule:deadline",
                evidence_ref=str(exc),
            )
            try:
                authz.check(d.task_id, d.source_agent, d.category)
            except UnauthorizedObjection as auth_exc:
                trace_unauthorized.append(f"超时异议未获授权：{auth_exc}")
            else:
                d.transition(ObjectionStatus.VERIFYING)
                d.transition(ObjectionStatus.VALIDATED)
                objections[d_oid] = d

        try:
            deadline.check("等待修正（revise）")
        except DeadlineExceeded as exc:
            _stop_for_deadline(exc)
            break
        attempts += 1
        target = max(blockers, key=lambda o: o.severity)
        candidate = revise(target, answer)

        # **`revise` 之后再查一次**：它本身就是「会等的地方」。
        # 只在调用前查，等于只防「已经超时还去调」，防不住「调用的这一下把预算等爆了」。
        try:
            deadline.check("修正返回（revise 已耗时）")
        except DeadlineExceeded as exc:
            _stop_for_deadline(exc)
            break

        if candidate is None:
            # 修正失败：该异议归档，不再重开（保证有界）。
            # **必须写 exit_reason**：归档 ≠ 解决。不写原因，`is_genuinely_resolved`
            # 就只能是假，而 `blocks_lock` 会据此继续否决 Lock —— 这正是我们想要的。
            target.transition(
                ObjectionStatus.ARCHIVED, exit_reason=ExitReason.REVISION_FAILED
            )
            archived.add(target.objection_id)
            break

        # ---- 4) 再验证（Re-validation）----
        reval = evaluate_answer(candidate, validator)
        revalidation = reval.to_payload()
        if reval.ok:
            answer = candidate
            revision = candidate
            revision_by = reviser_id or proposer
            # 修正后的答案若已满足某些异议所依据的规则，那些异议就算**已解决**。
            # 注意：不能只关闭被选中的那一条——同一轮里其它针对旧答案的异议会因此悬空，
            # 结果就是「修正成功却仍然阻断 Lock」。demo 第一版正是踩了这个坑（见 WORKLOG 会话 104）。
            # 边界：v1 里所有 checker 共用同一个 validator，所以一次复验对所有异议都成立；
            # 将来若不同 checker 用不同规则，必须逐条按各自规则复验。
            for other in objections.values():
                if other.status == ObjectionStatus.VALIDATED:
                    # **必须写 exit_reason=RESOLVED**：这是唯一能让
                    # `is_genuinely_resolved` 为真、从而不再挡住 Lock 的路径。
                    # 2026-10-28 之前这里没写原因 —— 于是 `is_genuinely_resolved`
                    # 在整个项目里**恒为假**（死代码），而 Lock 判定又只看 `is_blocking`，
                    # 两者合起来让「放弃」和「解决」在 Lock 眼里没有区别。
                    other.transition(
                        ObjectionStatus.RESOLVED, exit_reason=ExitReason.RESOLVED
                    )
                    other.transition(ObjectionStatus.ARCHIVED)
                    archived.add(other.objection_id)
        else:
            target.transition(
                ObjectionStatus.ARCHIVED, exit_reason=ExitReason.REVISION_FAILED
            )
            archived.add(target.objection_id)

    # **Lock 的门槛用 `blocks_lock`，不是 `is_blocking`。**
    #
    # 2026-10-28 修复：原来用 `is_blocking`，只认当前 `status == VALIDATED`。
    # 而「修正失败 → ARCHIVED」的异议当前状态已经不是 VALIDATED，于是被排除在
    # `pending` 之外，`lock_allowed` 变成 True —— **放弃被当成了解决**。
    #
    # 实测（1926 个结果 json / 69 条含 lock_allowed 的记录）：现有实验数据里
    # **没有任何一条**是被这个漏洞放行的（那些 case 恰好都有第二条异议仍停在
    # VALIDATED，靠运气挡住了锁）。所以这次修复**不改变任何已有实验结论**。
    pending = [
        o
        for o in objections.values()
        if blocks_lock(o, threshold, reliability, domain_match)
    ]
    return VDRRecord(
        task_id=task_id,
        proposer=proposer,
        original_answer=original_answer,
        objections=tuple(objections.values()),
        revision=revision,
        revision_by=revision_by,
        revalidation=revalidation,
        rounds=rounds,
        resolution_attempts=attempts,
        lock_allowed=not pending,
        unresolved_at_lock=len(pending),
        disputed=disputed,
        evidence_rejected=tuple(trace_evidence_rejected),
        unauthorized=tuple(trace_unauthorized),
        deadline_exceeded=deadline_exceeded,
    )


# ---------------------------------------------------------------- 归档后继（评审 06）
#: 同一条异议最多被「以新异议形式重新提出」几次。
#: 为什么要上限：归档如果可以被无限续命，恶意 Agent 只要不断补充新证据
#: 就能把结论永远卡在 lock_disputed。**允许一次**是因为新的可验证证据
#: 确实可能推翻旧的归档；**不允许无限次**是因为那不是新证据，是拖延。
DEFAULT_MAX_SUPERSESSION_CHAIN = 1


def supersession_depth(obj: Objection, by_id: dict[str, Objection]) -> int:
    """沿 `supersedes` 链回溯，返回这条异议的**代次**。

    - 不是任何归档的后继 ⇒ ``0``；
    - 它取代的那条本身也是某条的后继 ⇒ ``1``；
    - 依此类推。

    链上出现环、或指向一个不存在的 ID ⇒ 抛 ``ValueError``。
    这两种情况都说明审计链坏了，不能静悄悄地当成 0 代。
    """
    depth = 0
    seen: set[str] = set()
    cursor = obj.supersedes
    while cursor:
        if cursor in seen:
            raise ValueError(f"supersedes 链出现环（异议 {obj.objection_id}）")
        seen.add(cursor)
        depth += 1
        previous = by_id.get(cursor)
        if previous is None:
            raise ValueError(
                f"supersedes 指向不存在的异议 {cursor!r}（异议 {obj.objection_id}）"
            )
        cursor = previous.supersedes
    return depth


def reopen_as_new(
    archived: Objection,
    *,
    round: int,
    claim: str,
    evidence_ref: str,
    by_id: dict[str, Objection],
    verification_method: str | None = None,
    max_chain: int = DEFAULT_MAX_SUPERSESSION_CHAIN,
) -> Objection:
    """把一条**已归档**的异议以**新异议**的形式重新提出（不改原异议的状态）。

    为什么不是「复活」
    ------------------
    `ARCHIVED` 是终态，状态机里 `ARCHIVED: frozenset()` —— 没有出边。
    直接开一条 `ARCHIVED → OPEN` 的边会让「归档」失去意义，
    而且恶意 Agent 可以靠不断补证据无限续命，把结论永久卡在 `lock_disputed`。

    所以：**原异议永远是 `ARCHIVED`，新异议是独立的一条**，
    通过 :attr:`Objection.supersedes` 指回它。两者都在审计链上，谁也没被抹掉。

    防滥用
    ------
    - 只接受 `archived.status == ARCHIVED` 的异议；
    - 代次超过 `max_chain` 直接拒绝（默认 1 代）；
    - 新异议的 `objection_id` 仍由内容哈希生成，**内容必须与旧的实质不同**，
      否则会撞回同一个 ID —— 那时明确报错，而不是悄悄返回旧对象。

    :returns: 一条新的 `OPEN` 异议，`supersedes` 指向 `archived.objection_id`。
    :raises ValueError: 原异议未归档 / 代次超限 / 内容与已存在异议重复。
    """
    if archived.status != ObjectionStatus.ARCHIVED:
        raise ValueError(
            f"只能从已归档的异议派生新异议；{archived.objection_id} 现在是 {archived.status}"
        )

    if max_chain < 0:
        raise ValueError("max_chain 不能为负")

    # 先算「这条归档本身是第几代」，新的就是它 +1
    parent_depth = supersession_depth(archived, by_id)
    if parent_depth + 1 > max_chain:
        raise ValueError(
            f"重新提出的代次超限：{archived.objection_id} 已经是第 {parent_depth} 代，"
            f"上限 {max_chain} 代。要再提一次不是新证据，是拖延。"
        )

    new_id = _objection_id(
        archived.task_id, archived.source_agent, archived.target_agent,
        archived.category, claim,
    )
    if new_id in by_id:
        raise ValueError(
            f"这条异议已经存在（{new_id}）—— 重新提出时必须带上**新的、实质不同的**理由，"
            "否则就是重复提交"
        )

    return Objection(
        objection_id=new_id,
        task_id=archived.task_id,
        source_agent=archived.source_agent,
        target_agent=archived.target_agent,
        round=round,
        category=archived.category,
        claim=claim,
        severity=archived.severity,
        verification_method=verification_method or archived.verification_method,
        evidence_ref=evidence_ref,
        status=ObjectionStatus.OPEN,
        supersedes=archived.objection_id,
    )

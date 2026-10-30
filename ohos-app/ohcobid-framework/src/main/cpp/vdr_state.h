/*
 * VDR 异议状态机 · 原生实现
 *
 * **这是语义移植，不是重新设计。** 来源是 `src/ohcobid/protocol/vdr.py`，
 * ArkTS 版在 `VdrStateMachine.ets`，本文件是该状态机的 C 版。
 * 三处实现的迁移表、阈值、幂等规则、非法迁移行为必须一致 ——
 * 否则同一个异议在不同层里 `history` 长度不同，「逐位一致」这句话就不成立。
 *
 * ## 迁移表（与 Python 的 LEGAL_TRANSITIONS 逐条对应）
 *
 *     OPEN      → VERIFYING
 *     VERIFYING → VALIDATED | REJECTED
 *     VALIDATED → RESOLVED | ARCHIVED
 *     REJECTED  → ARCHIVED
 *     RESOLVED  → ARCHIVED
 *     ARCHIVED  → （空集：不得复活）
 *
 * 明确禁止：`ARCHIVED → OPEN`（复活）、`OPEN → RESOLVED`（跳过验证等于没有证据）。
 *
 * ## 四条不变量
 *
 * 1. 不可跳过验证：`OPEN` 不能直接到 `RESOLVED`
 * 2. 不可复活：`ARCHIVED` 出度为 0
 * 3. 同状态幂等：`transition(x)` 在已是 x 时不报错、不记录
 * 4. 非法迁移必被拒：不在白名单里的迁移返回错误码
 *
 * ## 与 Python 的一处有意差异
 *
 * Python 的 `is_resolved` 把 `ARCHIVED` 也算「已解决」。本实现同时提供两个：
 *   oc_vdr_is_resolved           —— 与 Python 一致（RESOLVED 或 ARCHIVED）
 *   oc_vdr_is_genuinely_resolved —— 严格版（只认 RESOLVED 且有 exit_reason）
 */
#ifndef OHCOBID_VDR_STATE_H
#define OHCOBID_VDR_STATE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/** 异议生命周期状态。数值不是协议的一部分，传输时一律用名字。 */
typedef enum {
    OC_VDR_OPEN = 0,
    OC_VDR_VERIFYING = 1,
    OC_VDR_VALIDATED = 2,
    OC_VDR_REJECTED = 3,
    OC_VDR_RESOLVED = 4,
    OC_VDR_ARCHIVED = 5,
    /* **暂缓**：证据不足以判断但潜在影响严重 —— 锁不上。
     * 与 Python `ObjectionStatus.SUSPENDED` / ArkTS `ObjectionStatus.SUSPENDED` 同名同义。
     * 出口只有一条：回到 VERIFYING（补充证据后重新验证）。 */
    OC_VDR_SUSPENDED = 6,
    /* 未知状态：出度为 0，任何迁移都会被拒（与 ArkTS 的 `return []` 对应） */
    OC_VDR_UNKNOWN = 7
} oc_vdr_status;

/** 阻断阈值：有效反对的严重度达到它才允许阻断 Lock。 */
#define OC_VDR_BLOCKING_THRESHOLD 0.6

/** 硬上限 —— 不是可调参数，是终止性证明的一部分。 */
#define OC_VDR_MAX_ROUNDS 2
#define OC_VDR_RESOLUTION_BUDGET 1

/** 退出阻断状态的原因。空串表示尚未退出。 */
#define OC_VDR_EXIT_NONE ""
#define OC_VDR_EXIT_RESOLVED "resolved"
#define OC_VDR_EXIT_EVIDENCE_REJECTED "evidence_rejected"
#define OC_VDR_EXIT_UNVERIFIABLE "unverifiable"
#define OC_VDR_EXIT_BUDGET_EXHAUSTED "budget_exhausted"
#define OC_VDR_EXIT_RISK_ACCEPTED "risk_accepted"

#define OC_VDR_ID_CAP 64
#define OC_VDR_REASON_CAP 32
#define OC_VDR_HISTORY_CAP 8

/** 错误码 */
#define OC_VDR_OK 0
#define OC_VDR_ERR_NULL (-1)
#define OC_VDR_ERR_ILLEGAL (-2)      /**< 非法迁移 */
#define OC_VDR_ERR_HISTORY_FULL (-3) /**< history 放不下（不静默丢记录） */

/** 一条带生命周期的异议。 */
typedef struct {
    char objection_id[OC_VDR_ID_CAP];
    double severity;
    oc_vdr_status status;
    /** 迁移历史（记录「目标状态」，与 Python 的 history 语义一致）。 */
    oc_vdr_status history[OC_VDR_HISTORY_CAP];
    size_t history_len;
    char exit_reason[OC_VDR_REASON_CAP];
} oc_vdr_objection;

/**
 * 初始化。**初始状态也要写进 history** ——
 * 与 Python 的 `__post_init__`、ArkTS 构造函数同语义：
 * `history` 第一格就是 `OPEN`，否则构造那一刻在审计链里看不见。
 *
 * @param id      异议 id（拷进定长缓冲，超长截断）
 * @param severity 严重度 [0,1]
 */
int oc_vdr_init(oc_vdr_objection *o, const char *id, double severity);

/**
 * 状态迁移并留痕。
 *
 * 三条规则（与 Python/ArkTS 一致）：
 * 1. 同状态幂等：不报错、不记录；
 * 2. 只允许白名单迁移，否则返回 OC_VDR_ERR_ILLEGAL；
 * 3. 迁移成功才记录，`history` 追加的是**目标状态**。
 *
 * @param exit_reason 可为 NULL（不写）；非 NULL 时写入 `exit_reason`
 */
int oc_vdr_transition(oc_vdr_objection *o, oc_vdr_status to, const char *exit_reason);

/** 与 Python 的 is_resolved 一致：RESOLVED 与 ARCHIVED 都算。 */
int oc_vdr_is_resolved(const oc_vdr_objection *o);

/** 严格版：只有 RESOLVED 且写明了 exit_reason 才算真的解决。 */
int oc_vdr_is_genuinely_resolved(const oc_vdr_objection *o);

/** 该异议是否应当阻断锁（VALIDATED 且严重度达到阈值）。 */
int oc_vdr_blocks_lock(const oc_vdr_objection *o);

/** 状态名（小写对外、大写是枚举名 —— 这里返回大写，与 Python/ArkTS 同名）。 */
const char *oc_vdr_status_name(oc_vdr_status s);

/** 名字转状态；未知名字返回 OC_VDR_UNKNOWN。 */
oc_vdr_status oc_vdr_status_from_name(const char *name);

/** 从状态出发允许的目标集合，写进 out（容量 cap），返回条数。 */
size_t oc_vdr_legal_targets(oc_vdr_status from, oc_vdr_status *out, size_t cap);

/**
 * 把一条帧体当成命令执行，结果写进 reply（NUL 结尾）。
 *
 * 支持的命令（大小写敏感，纯文本，不需要 JSON 解析）：
 *   RESET:<severity>   重置为一条新异议
 *   OPEN / VERIFY / VALIDATE / REJECT / RESOLVE / ARCHIVE
 *   STATUS             查询
 *
 * 返回写出的字节数（不含 NUL）；**不认识的命令返回 0**，
 * 调用方据此回落到「ACK 回显」—— 这样最简单的连通性检查仍然可用。
 */
size_t oc_vdr_handle_command(oc_vdr_objection *o, const char *body, size_t body_len,
                             char *reply, size_t reply_cap);

#ifdef __cplusplus
}
#endif

#endif /* OHCOBID_VDR_STATE_H */

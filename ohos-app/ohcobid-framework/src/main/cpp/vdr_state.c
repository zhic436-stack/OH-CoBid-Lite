/*
 * VDR 异议状态机 · 原生实现
 *
 * 迁移表与 Python (`protocol/vdr.py`)、ArkTS (`VdrStateMachine.ets`) 逐条对应。
 * 详见 vdr_state.h 的文档注释。
 */
#include "vdr_state.h"
#include <string.h>

#include "oc_appevent.h"
#include "oc_dfx.h"

/* 用下标循环拷字符串，不依赖 <string.h> —— 与 frame_codec 同理，
 * 让这一层在最小 libc 环境里也能编。 */
static void copy_into(char *dst, size_t cap, const char *src) {
    if (dst == NULL || cap == 0) {
        return;
    }
    size_t i = 0;
    if (src != NULL) {
        for (; i + 1 < cap && src[i] != '\0'; i++) {
            dst[i] = src[i];
        }
    }
    dst[i] = '\0';
}

const char *oc_vdr_status_name(oc_vdr_status s) {
    switch (s) {
        case OC_VDR_OPEN: return "OPEN";
        case OC_VDR_VERIFYING: return "VERIFYING";
        case OC_VDR_VALIDATED: return "VALIDATED";
        case OC_VDR_REJECTED: return "REJECTED";
        case OC_VDR_RESOLVED: return "RESOLVED";
        case OC_VDR_ARCHIVED: return "ARCHIVED";
    case OC_VDR_SUSPENDED: return "SUSPENDED";
        default: return "UNKNOWN";
    }
}

oc_vdr_status oc_vdr_status_from_name(const char *name) {
    if (name == NULL) {
        return OC_VDR_UNKNOWN;
    }
    /* 手写比较：只有 6 个名字，不值得为它引入 <string.h> 的 strcmp */
    static const struct {
        const char *name;
        oc_vdr_status value;
    } TABLE[] = {
        {"OPEN", OC_VDR_OPEN},       {"VERIFYING", OC_VDR_VERIFYING},
        {"VALIDATED", OC_VDR_VALIDATED}, {"REJECTED", OC_VDR_REJECTED},
        {"RESOLVED", OC_VDR_RESOLVED},   {"ARCHIVED", OC_VDR_ARCHIVED},
    {"SUSPENDED", OC_VDR_SUSPENDED},
    };
    for (size_t k = 0; k < sizeof(TABLE) / sizeof(TABLE[0]); k++) {
        const char *a = TABLE[k].name;
        const char *b = name;
        while (*a != '\0' && *b != '\0' && *a == *b) {
            a++;
            b++;
        }
        if (*a == '\0' && *b == '\0') {
            return TABLE[k].value;
        }
    }
    return OC_VDR_UNKNOWN;
}

size_t oc_vdr_legal_targets(oc_vdr_status from, oc_vdr_status *out, size_t cap) {
    if (out == NULL || cap == 0) {
        return 0;
    }
    size_t n = 0;
    switch (from) {
        case OC_VDR_OPEN:
            out[n++] = OC_VDR_VERIFYING;
            break;
        case OC_VDR_VERIFYING:
            out[n++] = OC_VDR_VALIDATED;
            out[n++] = OC_VDR_REJECTED;
            out[n++] = OC_VDR_SUSPENDED;    /* 验证不了但严重度高 -> 暂缓 */
            break;
        case OC_VDR_SUSPENDED:
            /* **只有一条出口**：回到 VERIFYING（补充证据后重新验证）。
             * 刻意不给 ARCHIVED —— 不许用归档绕过暂缓。 */
            out[n++] = OC_VDR_VERIFYING;
            break;
        case OC_VDR_VALIDATED:
            out[n++] = OC_VDR_RESOLVED;
            out[n++] = OC_VDR_ARCHIVED;
            break;
        case OC_VDR_REJECTED:
            out[n++] = OC_VDR_ARCHIVED;
            break;
        case OC_VDR_RESOLVED:
            out[n++] = OC_VDR_ARCHIVED;
            break;
        case OC_VDR_ARCHIVED:
            /* 空集：不可复活 */
            break;
        default:
            /* 未知状态：出度为 0 */
            break;
    }
    return n > cap ? cap : n;
}

int oc_vdr_init(oc_vdr_objection *o, const char *id, double severity) {
    if (o == NULL) {
        return OC_VDR_ERR_NULL;
    }
    copy_into(o->objection_id, sizeof(o->objection_id), id);
    o->severity = severity;
    o->status = OC_VDR_OPEN;
    o->history_len = 0;
    o->exit_reason[0] = '\0';
    /* 初始状态也入 history —— 与 Python 的 __post_init__、ArkTS 构造函数同语义 */
    o->history[o->history_len++] = o->status;
    return OC_VDR_OK;
}

int oc_vdr_transition(oc_vdr_objection *o, oc_vdr_status to, const char *exit_reason) {
    if (o == NULL) {
        return OC_VDR_ERR_NULL;
    }

    /* ① 同状态幂等：不报错、不记录 */
    if (to == o->status) {
        return OC_VDR_OK;
    }

    /* ② 白名单校验 */
    oc_vdr_status allowed[4];
    const size_t n = oc_vdr_legal_targets(o->status, allowed, 4);
    int found = 0;
    for (size_t i = 0; i < n; i++) {
        if (allowed[i] == to) {
            found = 1;
            break;
        }
    }
    if (!found) {
        oc_event_illegal(oc_vdr_status_name(o->status), oc_vdr_status_name(to));
        OC_LOG_W(OC_TAG_VDR, "illegal transition %s -> %s rejected",
                 oc_vdr_status_name(o->status), oc_vdr_status_name(to));
        return OC_VDR_ERR_ILLEGAL;
    }

    /* ③ 迁移成功才记录 */
    if (o->history_len >= OC_VDR_HISTORY_CAP) {
        /* 不静默丢审计记录：宁可报错让上层知道历史装不下了 */
        return OC_VDR_ERR_HISTORY_FULL;
    }
    OC_LOG_I(OC_TAG_VDR, "transition %s -> %s (history=%zu)",
             oc_vdr_status_name(o->status), oc_vdr_status_name(to), o->history_len + 1);
    o->status = to;
    o->history[o->history_len++] = to;
    if (exit_reason != NULL) {
        copy_into(o->exit_reason, sizeof(o->exit_reason), exit_reason);
    }
    return OC_VDR_OK;
}

int oc_vdr_is_resolved(const oc_vdr_objection *o) {
    if (o == NULL) {
        return 0;
    }
    return o->status == OC_VDR_RESOLVED || o->status == OC_VDR_ARCHIVED;
}

/** 在 history 里找某个状态。**看历史，不看当前状态。** */
static int history_contains(const oc_vdr_objection *o, oc_vdr_status s) {
    for (size_t i = 0; i < o->history_len; i++) {
        if (o->history[i] == s) {
            return 1;
        }
    }
    return 0;
}

/*
 * **2026-10-31 修正（与 Python / ArkTS 同源的缺陷）。**
 *
 * 原实现是 `status == RESOLVED && exit_reason[0] != '\0'` —— 看**当前状态**。
 * 但状态机里 RESOLVED 之后必然 ARCHIVED，所以完整生命周期走完后
 * 这个函数**恒为 0**。
 *
 * Python 侧 2026-10-28 修过同一个 bug，ArkTS 与 C **当时都没同步** ——
 * 直到 2026-10-31 的跨语言行为一致性测试暴露出来
 * （`tests/test_vdr_behavior_conformance.py`）。
 *
 * **改法：看 history。**
 */
int oc_vdr_is_genuinely_resolved(const oc_vdr_objection *o) {
    if (o == NULL) {
        return 0;
    }
    return history_contains(o, OC_VDR_RESOLVED)
        && strcmp(o->exit_reason, "resolved") == 0;
}

/*
 * **2026-10-31 修正 —— 核心不变量在 C 实现上之前根本不成立。**
 *
 * 原实现是 `status == VALIDATED && severity >= 阈值`，看当前状态。
 * 后果：一条 VALIDATED 之后被 ARCHIVED 的高权重异议**不再阻断** ——
 * 那正是「放弃不等于解决」要挡的东西。
 *
 * 判定顺序与 Python `blocks_lock` 一致：
 *   1. 真解决了 -> 放行；
 *   2. 曾经 SUSPENDED -> **无条件阻断**；
 *   3. 历史里没有 VALIDATED -> 不阻断；
 *   4. 其余 -> 权重达阈值才阻断。
 */
int oc_vdr_blocks_lock(const oc_vdr_objection *o) {
    if (o == NULL) {
        return 0;
    }
    if (oc_vdr_is_genuinely_resolved(o)) {
        return 0;
    }
    if (history_contains(o, OC_VDR_SUSPENDED)) {
        return 1;
    }
    if (!history_contains(o, OC_VDR_VALIDATED)) {
        return 0;
    }
    return o->severity >= OC_VDR_BLOCKING_THRESHOLD;
}

/* ---------- 命令处理（供 TCP 服务端调用）---------- */

/* 把十进制串转 double；不引入 <stdlib.h> 的 atof（最小 libc 环境下不一定有） */
static double parse_double(const char *s, size_t len) {
    double v = 0.0;
    size_t i = 0;
    int neg = 0;
    if (i < len && (s[i] == '+' || s[i] == '-')) {
        neg = (s[i] == '-');
        i++;
    }
    while (i < len && s[i] >= '0' && s[i] <= '9') {
        v = v * 10.0 + (double)(s[i] - '0');
        i++;
    }
    if (i < len && s[i] == '.') {
        i++;
        double scale = 0.1;
        while (i < len && s[i] >= '0' && s[i] <= '9') {
            v += (double)(s[i] - '0') * scale;
            scale *= 0.1;
            i++;
        }
    }
    return neg ? -v : v;
}

static int starts_with(const char *s, size_t len, const char *prefix) {
    size_t i = 0;
    while (prefix[i] != '\0') {
        if (i >= len || s[i] != prefix[i]) {
            return 0;
        }
        i++;
    }
    return 1;
}

/* 写 "OK:<status>" 或 "ERR:<code>:<status>"，返回字节数 */
static size_t write_status(char *reply, size_t cap, int ok, const oc_vdr_objection *o) {
    const char *st = oc_vdr_status_name(o->status);
    size_t n = 0;
    const char *head = ok ? "OK:" : "ERR:";
    for (; *head != '\0' && n + 1 < cap; head++) {
        reply[n++] = *head;
    }
    if (!ok) {
        /* 错误码写一位数字就够（都是 -1..-3 的语义码，这里统一写 ILLEGAL 记 1） */
        if (n + 2 < cap) {
            reply[n++] = '1';
            reply[n++] = ':';
        }
    }
    for (const char *q = st; *q != '\0' && n + 1 < cap; q++) {
        reply[n++] = *q;
    }
    reply[n] = '\0';
    return n;
}

size_t oc_vdr_handle_command(oc_vdr_objection *o, const char *body, size_t body_len,
                             char *reply, size_t reply_cap) {
    if (o == NULL || body == NULL || reply == NULL || reply_cap < 8) {
        return 0;
    }

    /* RESET:<severity> —— 开一条新异议 */
    if (starts_with(body, body_len, "RESET")) {
        double sev = 0.8;
        if (body_len > 6 && body[5] == ':') {
            sev = parse_double(body + 6, body_len - 6);
        }
        oc_vdr_init(o, "conn", sev);
        return write_status(reply, reply_cap, 1, o);
    }

    /* STATUS —— 查询：OK:<status>:<history_len>:<blocks_lock> */
    if (starts_with(body, body_len, "STATUS")) {
        size_t n = write_status(reply, reply_cap, 1, o);
        if (n + 5 < reply_cap) {
            reply[n++] = ':';
            reply[n++] = (char)('0' + (o->history_len % 10));
            reply[n++] = ':';
            reply[n++] = (char)('0' + (oc_vdr_blocks_lock(o) ? 1 : 0));
            reply[n] = '\0';
        }
        return n;
    }

    /* 状态迁移命令 */
    oc_vdr_status target = OC_VDR_UNKNOWN;
    const char *reason = NULL;
    if (starts_with(body, body_len, "VERIFY")) {
        target = OC_VDR_VERIFYING;
    } else if (starts_with(body, body_len, "VALIDATE")) {
        target = OC_VDR_VALIDATED;
    } else if (starts_with(body, body_len, "REJECT")) {
        target = OC_VDR_REJECTED;
    } else if (starts_with(body, body_len, "RESOLVE")) {
        target = OC_VDR_RESOLVED;
        reason = OC_VDR_EXIT_RESOLVED;
    } else if (starts_with(body, body_len, "ARCHIVE")) {
        target = OC_VDR_ARCHIVED;
        reason = OC_VDR_EXIT_UNVERIFIABLE;
    } else if (starts_with(body, body_len, "OPEN")) {
        target = OC_VDR_OPEN;
    } else {
        return 0; /* 不认识：交给调用方回落到 ACK */
    }

    const int rc = oc_vdr_transition(o, target, reason);
    return write_status(reply, reply_cap, rc == OC_VDR_OK, o);
}

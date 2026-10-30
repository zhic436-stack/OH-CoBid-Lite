/*
 * vdr_state.c 的宿主侧单元测试
 *
 * 这套测试的重点不是「函数能跑」，而是**三处实现（Python / ArkTS / C）
 * 的语义是否真的一致**。所以每一条都对应 Python 端的一个测试或一条不变量。
 *
 * 特别是这四条（vdr_state.h 里列的不变量）：
 *   1. 不可跳过验证：OPEN 不能直接到 RESOLVED
 *   2. 不可复活：ARCHIVED 出度为 0
 *   3. 同状态幂等：transition(x) 在已是 x 时不报错、不记录
 *   4. 非法迁移必被拒
 */
#include <stdio.h>

#include "vdr_state.h"

static int g_pass = 0;
static int g_fail = 0;

#define CHECK(cond, fmt, ...)                                      \
    do {                                                           \
        if (cond) {                                                \
            g_pass++;                                              \
        } else {                                                   \
            g_fail++;                                              \
            printf("  FAIL %s:%d  " fmt "\n", __FILE__, __LINE__,  \
                   ##__VA_ARGS__);                                 \
        }                                                          \
    } while (0)

/* ---------- 名字与迁移表 ---------- */

static void test_names_roundtrip(void) {
    const oc_vdr_status all[] = {OC_VDR_OPEN, OC_VDR_VERIFYING, OC_VDR_VALIDATED,
                                 OC_VDR_REJECTED, OC_VDR_RESOLVED, OC_VDR_ARCHIVED};
    for (size_t i = 0; i < sizeof(all) / sizeof(all[0]); i++) {
        const char *n = oc_vdr_status_name(all[i]);
        CHECK(oc_vdr_status_from_name(n) == all[i], "名字往返失败: %s", n);
    }
    CHECK(oc_vdr_status_from_name("NOPE") == OC_VDR_UNKNOWN, "未知名字应为 UNKNOWN");
    CHECK(oc_vdr_status_from_name(NULL) == OC_VDR_UNKNOWN, "NULL 名字应为 UNKNOWN");
    CHECK(oc_vdr_status_name(OC_VDR_UNKNOWN)[0] == 'U', "UNKNOWN 的显示名");
}

static void test_legal_targets(void) {
    oc_vdr_status buf[4];

    size_t n = oc_vdr_legal_targets(OC_VDR_OPEN, buf, 4);
    CHECK(n == 1 && buf[0] == OC_VDR_VERIFYING, "OPEN 出度应为 {VERIFYING}，实为 %zu", n);

    /* VERIFYING 现在有 **3** 条出口（2026-10-30 加 SUSPENDED）：
     *   VALIDATED / REJECTED / SUSPENDED */
    n = oc_vdr_legal_targets(OC_VDR_VERIFYING, buf, 4);
    CHECK(n == 3, "VERIFYING 出度应为 3，实为 %zu", n);

    n = oc_vdr_legal_targets(OC_VDR_VALIDATED, buf, 4);
    CHECK(n == 2, "VALIDATED 出度应为 2，实为 %zu", n);

    n = oc_vdr_legal_targets(OC_VDR_REJECTED, buf, 4);
    CHECK(n == 1 && buf[0] == OC_VDR_ARCHIVED, "REJECTED 只能到 ARCHIVED");

    n = oc_vdr_legal_targets(OC_VDR_RESOLVED, buf, 4);
    CHECK(n == 1 && buf[0] == OC_VDR_ARCHIVED, "RESOLVED 只能到 ARCHIVED");

    /* **SUSPENDED 只有一条出口**：回到 VERIFYING。
     * 刻意**不给** ARCHIVED —— 不许用归档绕过暂缓。 */
    n = oc_vdr_legal_targets(OC_VDR_SUSPENDED, buf, 4);
    CHECK(n == 1 && buf[0] == OC_VDR_VERIFYING,
          "SUSPENDED 只能到 VERIFYING（不能到 ARCHIVED）");

    /* 不变量 2：不可复活 */
    n = oc_vdr_legal_targets(OC_VDR_ARCHIVED, buf, 4);
    CHECK(n == 0, "ARCHIVED 出度必须为 0，实为 %zu", n);

    n = oc_vdr_legal_targets(OC_VDR_UNKNOWN, buf, 4);
    CHECK(n == 0, "未知状态出度必须为 0");
}

/* ---------- 初始状态与 history ---------- */

static void test_init_puts_initial_status_in_history(void) {
    /* 与 Python 的 __post_init__、ArkTS 构造函数同语义：
     * 构造那一刻就要在审计链里看得见。 */
    oc_vdr_objection o;
    CHECK(oc_vdr_init(&o, "obj-1", 0.8) == OC_VDR_OK, "init 失败");
    CHECK(o.status == OC_VDR_OPEN, "初始状态应为 OPEN");
    CHECK(o.history_len == 1, "history 长度应为 1，实为 %zu", o.history_len);
    CHECK(o.history[0] == OC_VDR_OPEN, "history[0] 应为 OPEN");
    CHECK(o.exit_reason[0] == '\0', "初始 exit_reason 应为空");
    CHECK(o.severity == 0.8, "severity 应保留");
}

static void test_id_truncation_is_safe(void) {
    /* 超长 id 只截断，不越界 */
    char long_id[256];
    for (int i = 0; i < 255; i++) {
        long_id[i] = 'x';
    }
    long_id[255] = '\0';
    oc_vdr_objection o;
    oc_vdr_init(&o, long_id, 0.5);
    CHECK(o.objection_id[OC_VDR_ID_CAP - 1] == '\0', "超长 id 必须被截断并以 NUL 结尾");
}

/* ---------- 迁移 ---------- */

static void test_happy_path_records_each_step(void) {
    oc_vdr_objection o;
    oc_vdr_init(&o, "obj-2", 0.9);

    CHECK(oc_vdr_transition(&o, OC_VDR_VERIFYING, NULL) == OC_VDR_OK, "OPEN→VERIFYING");
    CHECK(oc_vdr_transition(&o, OC_VDR_VALIDATED, NULL) == OC_VDR_OK, "VERIFYING→VALIDATED");
    CHECK(oc_vdr_transition(&o, OC_VDR_RESOLVED, OC_VDR_EXIT_RESOLVED) == OC_VDR_OK,
          "VALIDATED→RESOLVED");

    CHECK(o.history_len == 4, "history 应有 4 格，实为 %zu", o.history_len);
    CHECK(o.history[0] == OC_VDR_OPEN && o.history[3] == OC_VDR_RESOLVED,
          "history 内容错");
    CHECK(o.status == OC_VDR_RESOLVED, "终态应为 RESOLVED");
    CHECK(o.exit_reason[0] != '\0', "exit_reason 应被写入");
    CHECK(oc_vdr_is_resolved(&o) == 1, "is_resolved 应为 1");
    CHECK(oc_vdr_is_genuinely_resolved(&o) == 1, "有 exit_reason 时应 genuinely resolved");
}

static void test_idempotent_same_state(void) {
    /* 不变量 3：同状态幂等 —— 不报错、不记录 */
    oc_vdr_objection o;
    oc_vdr_init(&o, "obj-3", 0.5);
    const size_t before = o.history_len;

    CHECK(oc_vdr_transition(&o, OC_VDR_OPEN, NULL) == OC_VDR_OK, "同状态迁移应成功");
    CHECK(o.history_len == before, "同状态迁移不应记录，history %zu → %zu", before,
          o.history_len);
    CHECK(o.status == OC_VDR_OPEN, "状态不变");
}

static void test_cannot_skip_verification(void) {
    /* 不变量 1：OPEN 不能直接到 RESOLVED */
    oc_vdr_objection o;
    oc_vdr_init(&o, "obj-4", 0.5);
    CHECK(oc_vdr_transition(&o, OC_VDR_RESOLVED, NULL) == OC_VDR_ERR_ILLEGAL,
          "OPEN→RESOLVED 必须被拒");
    CHECK(o.status == OC_VDR_OPEN, "被拒后状态不应改变");
    CHECK(o.history_len == 1, "被拒后不应留痕");
}

static void test_cannot_resurrect(void) {
    /* 不变量 2：ARCHIVED 之后不能复活 */
    oc_vdr_objection o;
    oc_vdr_init(&o, "obj-5", 0.5);
    oc_vdr_transition(&o, OC_VDR_VERIFYING, NULL);
    oc_vdr_transition(&o, OC_VDR_REJECTED, NULL);
    oc_vdr_transition(&o, OC_VDR_ARCHIVED, OC_VDR_EXIT_EVIDENCE_REJECTED);
    CHECK(o.status == OC_VDR_ARCHIVED, "应已 ARCHIVED");

    CHECK(oc_vdr_transition(&o, OC_VDR_OPEN, NULL) == OC_VDR_ERR_ILLEGAL,
          "ARCHIVED→OPEN 必须被拒（不可复活）");
    CHECK(oc_vdr_transition(&o, OC_VDR_VERIFYING, NULL) == OC_VDR_ERR_ILLEGAL,
          "ARCHIVED→VERIFYING 必须被拒");
    CHECK(o.status == OC_VDR_ARCHIVED, "状态不应改变");
}

static void test_all_illegal_transitions_rejected(void) {
    /* 穷举：对每个状态，把不在白名单里的目标逐个试一遍，全部必须被拒 */
    const oc_vdr_status all[] = {OC_VDR_OPEN, OC_VDR_VERIFYING, OC_VDR_VALIDATED,
                                 OC_VDR_REJECTED, OC_VDR_RESOLVED, OC_VDR_ARCHIVED};
    for (size_t i = 0; i < 6; i++) {
        oc_vdr_status allowed[4];
        const size_t n = oc_vdr_legal_targets(all[i], allowed, 4);
        for (size_t j = 0; j < 6; j++) {
            if (all[j] == all[i]) {
                continue; /* 同状态是幂等，不是非法 */
            }
            int is_allowed = 0;
            for (size_t k = 0; k < n; k++) {
                if (allowed[k] == all[j]) {
                    is_allowed = 1;
                    break;
                }
            }
            if (is_allowed) {
                continue;
            }
            /* 构造一个处于 all[i] 的异议：沿一条合法路径走到底 */
            oc_vdr_objection o;
            oc_vdr_init(&o, "probe", 0.5);
            if (all[i] == OC_VDR_OPEN) {
                /* 已在 OPEN */
            } else if (all[i] == OC_VDR_VERIFYING) {
                oc_vdr_transition(&o, OC_VDR_VERIFYING, NULL);
            } else if (all[i] == OC_VDR_REJECTED) {
                oc_vdr_transition(&o, OC_VDR_VERIFYING, NULL);
                oc_vdr_transition(&o, OC_VDR_REJECTED, NULL);
            } else if (all[i] == OC_VDR_VALIDATED) {
                oc_vdr_transition(&o, OC_VDR_VERIFYING, NULL);
                oc_vdr_transition(&o, OC_VDR_VALIDATED, NULL);
            } else if (all[i] == OC_VDR_RESOLVED) {
                oc_vdr_transition(&o, OC_VDR_VERIFYING, NULL);
                oc_vdr_transition(&o, OC_VDR_VALIDATED, NULL);
                oc_vdr_transition(&o, OC_VDR_RESOLVED, OC_VDR_EXIT_RESOLVED);
            } else { /* ARCHIVED */
                oc_vdr_transition(&o, OC_VDR_VERIFYING, NULL);
                oc_vdr_transition(&o, OC_VDR_REJECTED, NULL);
                oc_vdr_transition(&o, OC_VDR_ARCHIVED, OC_VDR_EXIT_EVIDENCE_REJECTED);
            }
            CHECK(o.status == all[i], "构造 %s 状态失败", oc_vdr_status_name(all[i]));
            CHECK(oc_vdr_transition(&o, all[j], NULL) == OC_VDR_ERR_ILLEGAL,
                  "%s → %s 应被拒", oc_vdr_status_name(all[i]), oc_vdr_status_name(all[j]));
        }
    }
}

/* ---------- 阻断与「真的解决」 ---------- */

static void test_blocks_lock_threshold(void) {
    oc_vdr_objection o;

    /* 达到阈值：阻断 */
    oc_vdr_init(&o, "b1", 0.6);
    oc_vdr_transition(&o, OC_VDR_VERIFYING, NULL);
    oc_vdr_transition(&o, OC_VDR_VALIDATED, NULL);
    CHECK(oc_vdr_blocks_lock(&o) == 1, "severity=0.6 应阻断（阈值是 >=）");

    /* 低于阈值：不阻断 */
    oc_vdr_init(&o, "b2", 0.59);
    oc_vdr_transition(&o, OC_VDR_VERIFYING, NULL);
    oc_vdr_transition(&o, OC_VDR_VALIDATED, NULL);
    CHECK(oc_vdr_blocks_lock(&o) == 0, "severity=0.59 不应阻断");

    /* 状态不对：不阻断 */
    oc_vdr_init(&o, "b3", 0.99);
    CHECK(oc_vdr_blocks_lock(&o) == 0, "OPEN 状态即使 severity 高也不阻断");
}

static void test_archived_is_resolved_but_not_genuine(void) {
    /*
     * 这条是「归档 ≠ 已解决」的表达。
     * Python 的 is_resolved 把 ARCHIVED 也算解决（为保持既有实验语义）；
     * 严格版只认 RESOLVED 且有 exit_reason。两套都必须能问。
     */
    oc_vdr_objection o;
    oc_vdr_init(&o, "g1", 0.5);
    oc_vdr_transition(&o, OC_VDR_VERIFYING, NULL);
    oc_vdr_transition(&o, OC_VDR_VALIDATED, NULL);
    oc_vdr_transition(&o, OC_VDR_ARCHIVED, OC_VDR_EXIT_UNVERIFIABLE);

    CHECK(o.status == OC_VDR_ARCHIVED, "应已 ARCHIVED");
    CHECK(oc_vdr_is_resolved(&o) == 1, "与 Python 一致：ARCHIVED 算 resolved");
    CHECK(oc_vdr_is_genuinely_resolved(&o) == 0, "严格版：ARCHIVED 不算真的解决");

    /* RESOLVED 但没写 exit_reason：宽版算、严格版不算 */
    oc_vdr_objection p;
    oc_vdr_init(&p, "g2", 0.5);
    oc_vdr_transition(&p, OC_VDR_VERIFYING, NULL);
    oc_vdr_transition(&p, OC_VDR_VALIDATED, NULL);
    oc_vdr_transition(&p, OC_VDR_RESOLVED, NULL); /* 不传原因 */
    CHECK(oc_vdr_is_resolved(&p) == 1, "RESOLVED 算 resolved");
    CHECK(oc_vdr_is_genuinely_resolved(&p) == 0, "没写 exit_reason 不算 genuinely");
}

static void test_null_safety(void) {
    CHECK(oc_vdr_init(NULL, "x", 0) == OC_VDR_ERR_NULL, "init(NULL) 应报错");
    CHECK(oc_vdr_transition(NULL, OC_VDR_VERIFYING, NULL) == OC_VDR_ERR_NULL,
          "transition(NULL) 应报错");
    CHECK(oc_vdr_is_resolved(NULL) == 0, "is_resolved(NULL) 应为 0");
    CHECK(oc_vdr_is_genuinely_resolved(NULL) == 0, "genuinely(NULL) 应为 0");
    CHECK(oc_vdr_blocks_lock(NULL) == 0, "blocks_lock(NULL) 应为 0");
    oc_vdr_status buf[2];
    CHECK(oc_vdr_legal_targets(OC_VDR_OPEN, NULL, 2) == 0, "legal_targets(NULL) 应为 0");
    CHECK(oc_vdr_legal_targets(OC_VDR_OPEN, buf, 0) == 0, "cap=0 应为 0");
}

static void test_constants_match_python(void) {
    /* 这三个数不是可调参数，是终止性证明的一部分 —— 改了要同步改三处实现 */
    CHECK(OC_VDR_BLOCKING_THRESHOLD == 0.6, "BLOCKING_THRESHOLD 应为 0.6");
    CHECK(OC_VDR_MAX_ROUNDS == 2, "MAX_ROUNDS 应为 2");
    CHECK(OC_VDR_RESOLUTION_BUDGET == 1, "RESOLUTION_BUDGET 应为 1");
}

int main(void) {
    printf("VDR 状态机 宿主测试（三处实现同语义）\n");

    test_names_roundtrip();
    test_legal_targets();
    test_init_puts_initial_status_in_history();
    test_id_truncation_is_safe();
    test_happy_path_records_each_step();
    test_idempotent_same_state();
    test_cannot_skip_verification();
    test_cannot_resurrect();
    test_all_illegal_transitions_rejected();
    test_blocks_lock_threshold();
    test_archived_is_resolved_but_not_genuine();
    test_null_safety();
    test_constants_match_python();

    printf("\n  通过 %d / 失败 %d\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}

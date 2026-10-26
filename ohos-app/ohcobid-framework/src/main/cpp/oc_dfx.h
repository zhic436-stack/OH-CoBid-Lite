/*
 * 原生侧 DFX：让 C 自己写日志
 *
 * ## 为什么需要这一层
 *
 * 之前 `hilog` 里那条 `A0c0b1/native: hello -> ...` 是 **ArkTS 发的** ——
 * 只是 tag 里带了 "native" 两个字。看起来像原生在说话，其实不是。
 *
 * 真正的原生 DFX 要满足两条：
 *   1. 日志由 C 代码在**自己的线程**里写出（不是 ArkTS 转述）；
 *   2. 关掉 ArkTS 那一侧之后，日志仍然出现 —— 这一条可以验证。
 *
 * ## 为什么内部先 vsnprintf
 *
 * OHOS 的 `OH_LOG_Print` 要求格式串里用 `%{public}s` 才会把内容打印出来，
 * 否则敏感内容被脱敏成 `<private>`。但 `%{public}` 是 OHOS 专有语法 ——
 * 宿主编译器（clang/zig）会直接报 `-Wformat` 错，宿主测试因此编不过。
 *
 * 所以：**调用方只写普通 `%d` / `%s`**，本层先 `vsnprintf` 成一条完整字符串，
 * 再交给 hilog 用一个固定的 `%{public}s` 打出去。
 * 调用方不用背 OHOS 的格式规则，宿主也能编。
 *
 * ## 宿主降级
 *
 * 非 OHOS 平台把输出打到 stderr，且**只在设了 OC_DFX_VERBOSE 时**才打 ——
 * 宿主测试默认安静，想调试时加一个环境变量。
 */
#ifndef OHCOBID_OC_DFX_H
#define OHCOBID_OC_DFX_H

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>

/*
 * 是否启用 hilog：
 *   · CMake 在 OHOS 构建里显式 `-DOC_HAS_HILOG=1`（见 CMakeLists.txt）
 *   · 不靠 `__linux__` 之类的猜测 —— 宿主也可能是 Linux，猜错会编不过
 */
#if defined(OC_HAS_HILOG) && OC_HAS_HILOG
#include <hilog/log.h>
#define OC_LOG_DOMAIN 0x0C0B
#endif

/** 本项目的固定标签：按子系统分开，便于 `hilog | grep OCSRV` 之类。 */
#define OC_TAG_SERVER "OCSRV"  /**< TCP 服务端 */
#define OC_TAG_VDR "OCVDR"     /**< 异议状态机 */
#define OC_TAG_CODEC "OCCODEC" /**< 分帧编解码 */

/** 单条日志的最大长度（截断而不是溢出）。 */
#define OC_LOG_MAX 512

#if defined(OC_HAS_HILOG) && OC_HAS_HILOG

static inline void oc_log_impl(unsigned int level, const char *tag, const char *fmt, ...) {
    char buf[OC_LOG_MAX];
    va_list ap;
    va_start(ap, fmt);
    (void)vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    /* 这里用 `%{public}s` —— 只有本层需要知道这个 OHOS 专有写法 */
    OH_LOG_Print(LOG_APP, (LogLevel)level, OC_LOG_DOMAIN, tag, "%{public}s", buf);
}

#define OC_LOG_I(tag, fmt, ...) oc_log_impl(LOG_INFO, tag, fmt, ##__VA_ARGS__)
#define OC_LOG_W(tag, fmt, ...) oc_log_impl(LOG_WARN, tag, fmt, ##__VA_ARGS__)
#define OC_LOG_E(tag, fmt, ...) oc_log_impl(LOG_ERROR, tag, fmt, ##__VA_ARGS__)

#else /* 宿主：打到 stderr，默认静音 */

static inline int oc_dfx_verbose(void) {
    static int cached = -1;
    if (cached < 0) {
        const char *v = getenv("OC_DFX_VERBOSE");
        cached = (v != NULL && v[0] != '0') ? 1 : 0;
    }
    return cached;
}

static inline void oc_log_impl(char level, const char *tag, const char *fmt, ...) {
    if (!oc_dfx_verbose()) {
        return;
    }
    char buf[OC_LOG_MAX];
    va_list ap;
    va_start(ap, fmt);
    (void)vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    fprintf(stderr, "[%c][%s] %s\n", level, tag, buf);
}

#define OC_LOG_I(tag, fmt, ...) oc_log_impl('I', tag, fmt, ##__VA_ARGS__)
#define OC_LOG_W(tag, fmt, ...) oc_log_impl('W', tag, fmt, ##__VA_ARGS__)
#define OC_LOG_E(tag, fmt, ...) oc_log_impl('E', tag, fmt, ##__VA_ARGS__)

#endif /* OC_HAS_HILOG */

#endif /* OHCOBID_OC_DFX_H */

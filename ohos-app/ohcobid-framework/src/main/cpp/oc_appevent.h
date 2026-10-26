/*
 * 原生侧结构化事件上报：hiAppEvent
 *
 * ## 与日志（hilog）的区别
 *
 * hilog 是**给人看的行**；hiAppEvent 是**给系统收的结构化事件** ——
 * 带 domain、事件名、若干类型化参数，会进系统的应用事件库，
 * 可以被 `hdc shell "hiappevent ..."` 或系统诊断工具捞出来。
 *
 * 项目的 ArkTS 侧早就在用（`AppEvent.ets`，domain `OHCOBID`，
 * 事件名 `OHCOBID_APP_START` / `OHCOBID_OBJECTION` / `OHCOBID_LOCK_DISPUTED`）。
 * 这个头文件让**原生层也能报同样的事件** ——
 * 在 C 里发生的事（服务端起停、帧往返、状态机非法迁移）由 C 自己报，
 * 而不是等 ArkTS 转述。
 *
 * ## 宿主降级
 *
 * 与 `oc_dfx.h` 同一套做法：`OC_HAS_HIAPPEVENT` 未定义时降级为空操作，
 * 宿主测试不需要为了一个事件上报去链接 OHOS 的库。
 */
#ifndef OHCOBID_OC_APPEVENT_H
#define OHCOBID_OC_APPEVENT_H

#if defined(OC_HAS_HIAPPEVENT) && OC_HAS_HIAPPEVENT
#include <hiappevent/hiappevent.h>
#include "oc_dfx.h"
#endif

/*
 * 与 `AppEvent.ets` 的 `APP_EVENT_DOMAIN` 一致 —— **必须一致**，
 * 否则同一个应用的事件会被系统分到两个域里去，诊断时找不全。
 */
#define OC_EVENT_DOMAIN "OHCOBID"

/* 事件名：前三个与 ArkTS 侧同名；后两个是原生层独有的（ArkTS 侧看不到这些内部量）*/
#define OC_EVENT_SERVER_START "OHCOBID_NATIVE_SERVER_START"
#define OC_EVENT_SERVER_STOP "OHCOBID_NATIVE_SERVER_STOP"
#define OC_EVENT_SERVER_FRAME "OHCOBID_NATIVE_SERVER_FRAME"
#define OC_EVENT_VDR_ILLEGAL "OHCOBID_NATIVE_VDR_ILLEGAL"
#define OC_EVENT_BENCH "OHCOBID_NATIVE_BENCH"

#if defined(OC_HAS_HIAPPEVENT) && OC_HAS_HIAPPEVENT

/*
 * 三个专用入口，而不是一个可变参数的通用入口。
 * 理由：hiAppEvent 的参数是**强类型**的（AddInt32Param / AddStringParam ...），
 * 包一层 varargs 反而要在里面做类型分派，得不偿失。
 * 只暴露真正需要的三种形状，代码短，也不会被人误用。
 */

/** 服务端生命周期：port + 一个标志位。 */
static inline void oc_event_server(const char *name, int port, int ok) {
    ParamList list = OH_HiAppEvent_CreateParamList();
    OH_HiAppEvent_AddInt32Param(list, "port", port);
    OH_HiAppEvent_AddInt32Param(list, "ok", ok);
    const int rc = OH_HiAppEvent_Write(OC_EVENT_DOMAIN, name, STATISTIC, list);
    OH_HiAppEvent_DestroyParamList(list);
    /* 把返回值打出来：0 才算写进去了。这是「事件真的上报了」的唯一直接证据。 */
    OC_LOG_I("OCEVT", "appevent %s rc=%d", name, rc);
}

/** 帧往返：收了多少帧、发了多少帧、多少字节。 */
static inline void oc_event_frames(long long frames_in, long long frames_out, long long bytes) {
    ParamList list = OH_HiAppEvent_CreateParamList();
    OH_HiAppEvent_AddInt64Param(list, "frames_in", frames_in);
    OH_HiAppEvent_AddInt64Param(list, "frames_out", frames_out);
    OH_HiAppEvent_AddInt64Param(list, "bytes", bytes);
    const int rc = OH_HiAppEvent_Write(OC_EVENT_DOMAIN, OC_EVENT_SERVER_FRAME, STATISTIC, list);
    OH_HiAppEvent_DestroyParamList(list);
    OC_LOG_I("OCEVT", "appevent FRAME rc=%d in=%lld out=%lld", rc, frames_in, frames_out);
}

/** 非法状态迁移：从哪到哪、被拒了几次。这是**唯一的 WARN 级事件**。 */
static inline void oc_event_illegal(const char *from, const char *to) {
    ParamList list = OH_HiAppEvent_CreateParamList();
    OH_HiAppEvent_AddStringParam(list, "from", from);
    OH_HiAppEvent_AddStringParam(list, "to", to);
    const int rc = OH_HiAppEvent_Write(OC_EVENT_DOMAIN, OC_EVENT_VDR_ILLEGAL, FAULT, list);
    OH_HiAppEvent_DestroyParamList(list);
    OC_LOG_W("OCEVT", "appevent ILLEGAL rc=%d %s->%s", rc, from, to);
}

#else /* 宿主：空操作 */

static inline void oc_event_server(const char *name, int port, int ok) {
    (void)name; (void)port; (void)ok;
}
static inline void oc_event_frames(long long frames_in, long long frames_out, long long bytes) {
    (void)frames_in; (void)frames_out; (void)bytes;
}
static inline void oc_event_illegal(const char *from, const char *to) {
    (void)from; (void)to;
}

#endif /* OC_HAS_HIAPPEVENT */

#endif /* OHCOBID_OC_APPEVENT_H */

/* bridge_resilience.h -- 帧读取的断线重连与坏帧恢复（评审 12）
 *
 * 为什么单独一个文件、而不是改在 softbus_bridge.c 里
 * ----------------------------------------------------
 * `softbus_bridge.c` 是**冻结**的（tag `bridge-channel-v1.0-verified`）：
 * DSoftBus 会话、listener 存储期、发送缓冲所有权、回调→tty 转发、宿主帧解析
 * 五项行为已经验收，冻住了。**往冻结文件里加逻辑，等于把已达到的验收一起打散。**
 *
 * 所以这一层拆出来：它只处理"从 fd 上读一个完整帧，遇到 EOF/坏帧怎么办"，
 * **不含任何 DSoftBus 调用**，因此可以在宿主机上编译并跑测试。
 *
 * 现状（2026-10-26）
 * ------------------
 * - TCP 路径：`softbus_bridge.c` 的 accept 循环已经能重连（accept → serve → close → 回到 accept）
 * - **tty/串口路径：不能** —— `ServeClient` 返回后直接 `return 0`，把 DSoftBus 注册全拆了
 * - **一个坏帧就能让 ServeClient 返回**（`length == 0 || length >= MAX_FRAME`），
 *   所以串口上只要收到一段垃圾，整条桥就没了
 *
 * 这个文件提供的就是补这两处的东西。**注意它还没有接进 softbus_bridge.c** ——
 * 接线需要重新交叉编译整桥，而本机没有 openEuler 的 sysroot，
 * 那一步在 `docs/C-BRIDGE-RECONNECT.md` 里写清了怎么补。
 */
#ifndef BRIDGE_RESILIENCE_H
#define BRIDGE_RESILIENCE_H

#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

/* 一次读帧的返回码。 */
enum {
    BRIDGE_FRAME_OK = 0,
    BRIDGE_FRAME_DEADLINE = -1,   /* 到点了，正常收工 */
    BRIDGE_FRAME_FATAL = -2       /* 不可恢复（fd 已失效），调用方必须重建连接 */
};

typedef struct {
    /*: 连续失败次数，用于指数退避。成功读到一帧就清零。 */
    int consecutive_failures;
    /*: 退避上限（微秒）。默认 1 秒。 */
    int max_backoff_us;
    /*: 连续坏帧（长度非法）多少次就判定为"流已失步"。默认 5。 */
    int max_bad_frames;
    /*: 已丢弃的坏帧计数，给审计用。 */
    long bad_frames;
    /*: 已跳过读失败的次数，给审计用。 */
    long read_retries;
} BridgeRetryState;

void BridgeRetryInit(BridgeRetryState *state);

/* 指数退避：第 n 次连续失败睡 base * 2^(n-1)，封顶 max_backoff_us。
 * 返回实际睡了多少微秒（调用方负责真正 usleep）。 */
int BridgeBackoffUs(const BridgeRetryState *state);

/* 从 fd 上读**一个完整帧**（4 字节大端长度 + body），带重连语义。
 *
 * 与"读失败就返回"的区别：
 * - EOF / EAGAIN / EINTR 等**暂时性**失败：退避后重试，直到 deadline；
 * - **长度非法**（0 或超过 max_len）：丢弃这一个坏帧、继续读下一个，
 *   连续超过 max_bad_frames 次才判 FATAL（说明流真的失步了，重试只会读到更多垃圾）；
 * - 成功读完一帧：把 consecutive_failures 清零。
 *
 * @param header      4 字节头缓冲区（调用方提供）
 * @param payload     帧体缓冲区
 * @param max_payload payload 容量；长度 >= max_payload 视为非法帧
 * @param deadline    绝对时间（time_t 语义），到了就返回 BRIDGE_FRAME_DEADLINE
 * @param now         取当前时间的回调，便于测试注入（真跑用 BridgeNow）
 * @param sleep_us    睡眠回调，便于测试注入（真跑用 BridgeUsleep），返回实际睡了多少
 * @return BRIDGE_FRAME_OK / BRIDGE_FRAME_DEADLINE / BRIDGE_FRAME_FATAL
 */
int BridgeReadFrame(int fd,
                    unsigned char *header,
                    char *payload,
                    size_t max_payload,
                    long deadline,
                    long (*now)(void *ctx),
                    int (*sleep_us)(long usec, void *ctx),
                    void *ctx,
                    BridgeRetryState *state);

/* 默认真实实现。 */
long BridgeNow(void *ctx);
int BridgeUsleep(long usec, void *ctx);

#ifdef __cplusplus
}
#endif

#endif /* BRIDGE_RESILIENCE_H */

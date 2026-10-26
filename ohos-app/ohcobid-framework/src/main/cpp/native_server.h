/*
 * 原生 TCP 服务端 · 头文件
 *
 * 这是本项目第一次让 C 代码**自己持有 socket、自己跑事件循环**。
 * 之前那层（frame_codec）是纯函数，被 ArkTS 调一下就返回；
 * 这一层是**长期驻留的原生线程**：它 accept 连接、读字节、切帧、回包。
 *
 * 设计上刻意保持最小：
 *   · 单线程 poll 循环，不用 epoll（OpenHarmony 上 poll 到处都有，行为也好理解）
 *   · 每连接 64KB 读缓冲 + 一个 carry 缓冲（半包靠它跨次拼接）
 *   · 收到一帧就回一帧 `ACK:<原body>`
 *   · 统计走一个只读结构，供 ArkTS 拉取
 *
 * 线程模型：一个 accept/poll 线程。所有共享状态只被这一个线程写，
 * 读方（stats）只读计数器的拷贝 —— 不做锁，因为只有一个写者，
 * 而且统计只要近似正确。**这是刻意的简化，写在注释里，不装作没有。**
 */
#ifndef OHCOBID_NATIVE_SERVER_H
#define OHCOBID_NATIVE_SERVER_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/** 最多同时接受多少条连接。超出时新连接被立刻关闭（不排队，避免拖垮循环）。 */
#define OC_SERVER_MAX_PEERS 8

/** 每连接读缓冲大小。 */
#define OC_SERVER_READ_CHUNK 65536

/** 统计快照。字段只写不读以外的语义：值可能差一两帧，用于展示足够。 */
typedef struct {
    int listening;          /**< 1 = 监听中 */
    int port;               /**< 实际绑定端口（传 0 时由内核分配） */
    uint64_t accepted;      /**< 累计接受过的连接数 */
    uint64_t frames_in;     /**< 累计收到的帧数 */
    uint64_t frames_out;    /**< 累计发出的帧数 */
    uint64_t bytes_in;      /**< 累计读到的字节数 */
    uint64_t bytes_out;     /**< 累计写出的字节数 */
    int peers;              /**< 当前活连接数 */
    int last_error;         /**< 最近一次错误码（0 = 无）*/
} OcServerStats;

/** 启动服务端。port=0 表示让内核挑一个空闲端口，启动后用 oc_server_stats 取。 */
int oc_server_start(uint16_t port);

/** 停止服务端并回收线程。可重复调用。 */
void oc_server_stop(void);

/** 取统计快照。返回 0 成功。 */
int oc_server_stats(OcServerStats *out);

/** 服务端是否在跑。 */
int oc_server_running(void);

/** 压测结果。全部在设备内测得，不经过 hdc / 端口转发。 */
typedef struct {
    int connections;      /**< 实际并发连接数 */
    int frames_per_conn;  /**< 每条连接发的帧数 */
    int ok;               /**< 1 = 全部收发正确 */
    uint64_t frames;      /**< 成功往返的帧总数 */
    uint64_t bytes;       /**< 往返总字节 */
    uint64_t elapsed_ns;  /**< 总耗时 */
} OcBenchResult;

/**
 * 并发压测：起服务端（端口 0），拉 conns 条连接，
 * 每连接发 frames_per_conn 帧并读回同样数量，最后关闭。
 *
 * 为什么放在原生层里做：如果从宿主机经 `hdc fport` 打过去，
 * 测到的瓶颈是端口转发，不是我们的 poll 循环。**要测的必须是自己的代码。**
 *
 * conns 会被夹到 OC_SERVER_MAX_PEERS（8）以内。
 */
int oc_server_bench(int conns, int frames_per_conn, OcBenchResult *out);

#ifdef __cplusplus
}
#endif

#endif /* OHCOBID_NATIVE_SERVER_H */

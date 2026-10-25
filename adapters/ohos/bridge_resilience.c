/* bridge_resilience.c -- 见 bridge_resilience.h 顶部的说明 */
#include "bridge_resilience.h"

#include <errno.h>
#include <string.h>
#include <time.h>

/* 生产构建是 aarch64-linux，永远走不到下面这段。
 * 它存在的唯一目的是让 `test_bridge_resilience.c` 能在 Windows 宿主机上编译运行 ——
 * 本机没有 openEuler sysroot，交叉编不出整桥，但这一层是纯 POSIX 逻辑，
 * 值得在宿主上真跑一遍而不是"看着对"。 */
#ifdef _WIN32
#include <io.h>
#define read _read
#define write _write
#define close _close
static int bridge_usleep_impl(long usec)
{
    /* 宿主测试用不到真实睡眠（测试都注入 sleep_us），这里只保证能链接。 */
    (void)usec;
    return 0;
}
#define usleep(usec) bridge_usleep_impl(usec)
#else
#include <unistd.h>
#endif

#define BRIDGE_DEFAULT_MAX_BACKOFF_US 1000000
#define BRIDGE_DEFAULT_MAX_BAD_FRAMES 5

void BridgeRetryInit(BridgeRetryState *state)
{
    if (state == NULL) {
        return;
    }
    memset(state, 0, sizeof(*state));
    state->max_backoff_us = BRIDGE_DEFAULT_MAX_BACKOFF_US;
    state->max_bad_frames = BRIDGE_DEFAULT_MAX_BAD_FRAMES;
}

int BridgeBackoffUs(const BridgeRetryState *state)
{
    if (state == NULL || state->consecutive_failures <= 0) {
        return 0;
    }
    int usec = 100000; /* 100 ms 起步 */
    for (int i = 1; i < state->consecutive_failures; i++) {
        if (usec >= state->max_backoff_us / 2) {
            usec = state->max_backoff_us;
            break;
        }
        usec *= 2;
    }
    if (usec > state->max_backoff_us) {
        usec = state->max_backoff_us;
    }
    return usec;
}

long BridgeNow(void *ctx)
{
    (void)ctx;
    return (long)time(NULL);
}

int BridgeUsleep(long usec, void *ctx)
{
    (void)ctx;
    if (usec > 0) {
        usleep((unsigned int)usec);
    }
    return (int)usec;
}

/* 读完 length 字节。返回 0 成功，-1 失败（errno 保留）。 */
static int ReadFullyBasic(int fd, void *buffer, size_t length)
{
    size_t done = 0;
    while (done < length) {
        ssize_t n = read(fd, (char *)buffer + done, length - done);
        if (n <= 0) {
            return -1;
        }
        done += (size_t)n;
    }
    return 0;
}

int BridgeReadFrame(int fd,
                    unsigned char *header,
                    char *payload,
                    size_t max_payload,
                    long deadline,
                    long (*now)(void *ctx),
                    int (*sleep_us)(long usec, void *ctx),
                    void *ctx,
                    BridgeRetryState *state)
{
    if (state == NULL) {
        return BRIDGE_FRAME_FATAL;
    }

    for (;;) {
        if (now(ctx) >= deadline) {
            return BRIDGE_FRAME_DEADLINE;
        }

        if (ReadFullyBasic(fd, header, 4) != 0) {
            /* 暂时性失败：退避后重试。EOF 在 tty 上是常态（无 host 客户端接入），
             * 不是拆桥的理由。 */
            state->consecutive_failures++;
            state->read_retries++;
            int usec = BridgeBackoffUs(state);
            if (sleep_us != NULL) {
                sleep_us(usec, ctx);
            }
            continue;
        }

        unsigned int length = ((unsigned int)header[0] << 24) | ((unsigned int)header[1] << 16) |
                              ((unsigned int)header[2] << 8) | (unsigned int)header[3];

        if (length == 0 || (size_t)length >= max_payload) {
            /* 坏帧：**不再 return**。原来的实现一个坏帧就把整条桥拆了。
             *
             * 这里刻意**不做"排掉残留字节"**：那需要再 read 一次，而 read 在
             * tty 和没数据的 socket 上**会阻塞** —— 那等于用一个更难发现的挂死
             * 换掉原来的直接退出。所以只 skip 这一个坏的帧头，接着读下一个。
             *
             * 如果流真的失步了（持续读到垃圾），max_bad_frames 会把它判成 FATAL，
             * 由调用方重建连接 —— 那才是该做的事。 */
            state->bad_frames++;
            if (state->bad_frames >= state->max_bad_frames) {
                return BRIDGE_FRAME_FATAL; /* 持续失步，重试只会读到更多垃圾 */
            }
            continue;
        }

        if (ReadFullyBasic(fd, payload, (size_t)length) != 0) {
            state->consecutive_failures++;
            state->read_retries++;
            int usec = BridgeBackoffUs(state);
            if (sleep_us != NULL) {
                sleep_us(usec, ctx);
            }
            continue;
        }

        payload[length] = '\0';
        state->consecutive_failures = 0; /* 成功读到一帧，退避清零 */
        state->bad_frames = 0;
        return BRIDGE_FRAME_OK;
    }
}

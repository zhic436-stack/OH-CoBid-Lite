/* test_bridge_resilience.c -- bridge_resilience.c 的宿主机测试（评审 12）
 *
 * 为什么这个测试能在没有 openEuler sysroot 的机器上跑：
 * bridge_resilience.c 里**没有任何 DSoftBus 调用**，只依赖 POSIX 的 read/pipe/time。
 * 所以用 zig 编成宿主机程序就能真跑，不需要交叉工具链、不需要设备。
 *
 * 这组测试要证明四件事（对应评审 12 的两处缺口）：
 * 1. **坏帧不再拆桥** —— 旧实现 length==0 就 return，整条桥没了；
 * 2. **连续坏帧到上限才判 FATAL** —— 偶尔一个坏帧不该致命，一直失步才该；
 * 3. **读失败会退避重试** —— EOF 在 tty 上是常态，不是拆桥理由；
 * 4. **到 deadline 正常收工**，不挂死。
 *
 * 编译：zig cc -o test_bridge_resilience test_bridge_resilience.c bridge_resilience.c
 */
#include "bridge_resilience.h"

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>

#ifdef _WIN32
/* 宿主测试用的 POSIX 垫片。生产（aarch64-linux）走不到。
 * pipe() 在 Windows 上叫 _pipe()，read/write/close 要加下划线。 */
#include <io.h>
#define pipe(fds) _pipe((fds), 65536, _O_BINARY)
#define read _read
#define write _write
#define close _close
#else
#include <unistd.h>
#endif

static int g_failures = 0;
static int g_checks = 0;

#define CHECK(cond, msg)                                                     \
    do {                                                                     \
        g_checks++;                                                          \
        if (!(cond)) {                                                       \
            printf("  FAIL %s (line %d)\n", (msg), __LINE__);                \
            g_failures++;                                                    \
        }                                                                    \
    } while (0)

/* ---- 注入用的假时钟与假睡眠 ---- */
typedef struct {
    long now;
    long slept_total;
    int sleep_calls;
} FakeCtx;

static long FakeNow(void *ctx) { return ((FakeCtx *)ctx)->now; }
static int FakeSleep(long usec, void *ctx)
{
    FakeCtx *c = (FakeCtx *)ctx;
    c->slept_total += usec;
    c->sleep_calls++;
    c->now += (usec / 1000) + 1; /* 每次睡眠推进一点假时钟，避免死循环 */
    return (int)usec;
}

/* ---- 往 fd 写一个长度前缀帧 ---- */
static void WriteFrame(int fd, const char *json)
{
    unsigned int n = (unsigned int)strlen(json);
    unsigned char h[4] = {
        (unsigned char)((n >> 24) & 0xFF), (unsigned char)((n >> 16) & 0xFF),
        (unsigned char)((n >> 8) & 0xFF), (unsigned char)(n & 0xFF)};
    (void)write(fd, h, 4);
    (void)write(fd, json, n);
}

static void WriteRawHeader(int fd, unsigned int length)
{
    unsigned char h[4] = {
        (unsigned char)((length >> 24) & 0xFF), (unsigned char)((length >> 16) & 0xFF),
        (unsigned char)((length >> 8) & 0xFF), (unsigned char)(length & 0xFF)};
    (void)write(fd, h, 4);
}

int main(void)
{
    char payload[4096];
    unsigned char header[4];
    BridgeRetryState st;

    printf("test_bridge_resilience\n");

    /* ---- 1. 正常帧 ---- */
    {
        int p[2];
        (void)pipe(p);
        WriteFrame(p[1], "{\"kind\":\"hello\"}");
        BridgeRetryInit(&st);
        FakeCtx c = {0, 0, 0};
        int rc = BridgeReadFrame(p[0], header, payload, sizeof(payload), 1000,
                                 FakeNow, FakeSleep, &c, &st);
        CHECK(rc == BRIDGE_FRAME_OK, "正常帧应当 OK");
        CHECK(strcmp(payload, "{\"kind\":\"hello\"}") == 0, "帧体内容应当一致");
        CHECK(st.consecutive_failures == 0, "成功后退避应当清零");
        close(p[0]);
        close(p[1]);
    }

    /* ---- 2. 一个坏帧不拆桥，后面还能读 ---- */
    {
        int p[2];
        (void)pipe(p);
        WriteRawHeader(p[1], 0);              /* 坏帧：长度 0 */
        WriteFrame(p[1], "{\"kind\":\"send\"}"); /* 紧接着是好帧 */
        BridgeRetryInit(&st);
        FakeCtx c = {0, 0, 0};
        int rc = BridgeReadFrame(p[0], header, payload, sizeof(payload), 1000,
                                 FakeNow, FakeSleep, &c, &st);
        CHECK(rc == BRIDGE_FRAME_OK, "一个坏帧之后仍应读到好帧（旧实现会拆桥）");
        CHECK(strcmp(payload, "{\"kind\":\"send\"}") == 0, "跳过坏帧后内容应当对了");
        CHECK(st.bad_frames == 0, "读到好帧后坏帧计数应当清零");
        close(p[0]);
        close(p[1]);
    }

    /* ---- 3. 连续坏帧到上限才 FATAL ---- */
    {
        int p[2];
        (void)pipe(p);
        for (int i = 0; i < 8; i++) {
            WriteRawHeader(p[1], 0);
        }
        BridgeRetryInit(&st);
        FakeCtx c = {0, 0, 0};
        int rc = BridgeReadFrame(p[0], header, payload, sizeof(payload), 100000,
                                 FakeNow, FakeSleep, &c, &st);
        CHECK(rc == BRIDGE_FRAME_FATAL, "一直失步应当判 FATAL");
        CHECK(st.bad_frames >= st.max_bad_frames, "坏帧计数应当到达上限");
        close(p[0]);
        close(p[1]);
    }

    /* ---- 4. 读失败会退避重试，而不是立刻返回 ---- */
    {
        int p[2];
        (void)pipe(p);
        close(p[1]); /* 写端关掉 ⇒ 读返回 EOF(0) ⇒ ReadFullyBasic 失败 */
        BridgeRetryInit(&st);
        FakeCtx c = {0, 0, 0};
        int rc = BridgeReadFrame(p[0], header, payload, sizeof(payload), 500,
                                 FakeNow, FakeSleep, &c, &st);
        CHECK(rc == BRIDGE_FRAME_DEADLINE, "EOF 持续到 deadline 应当返回 DEADLINE");
        CHECK(st.read_retries > 0, "应当发生过重试");
        CHECK(c.sleep_calls > 0, "应当退避过");
        CHECK(c.slept_total > 0, "退避总时长应当大于 0");
        close(p[0]);
    }

    /* ---- 5. 退避是指数增长的，且有上限 ---- */
    {
        BridgeRetryState s2;
        BridgeRetryInit(&s2);
        s2.consecutive_failures = 1;
        int a = BridgeBackoffUs(&s2);
        s2.consecutive_failures = 2;
        int b = BridgeBackoffUs(&s2);
        s2.consecutive_failures = 3;
        int c3 = BridgeBackoffUs(&s2);
        CHECK(a == 100000, "第 1 次退避应当是 100ms");
        CHECK(b == 200000, "第 2 次退避应当是 200ms");
        CHECK(c3 == 400000, "第 3 次退避应当是 400ms");
        s2.consecutive_failures = 100;
        CHECK(BridgeBackoffUs(&s2) == s2.max_backoff_us, "退避应当封顶");
    }

    printf("  %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

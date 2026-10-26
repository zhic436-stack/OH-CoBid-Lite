/*
 * native_server.c 的宿主侧集成测试
 *
 * 这不是单元测试 —— 它真的起一个 TCP 服务端、真的连上去、真的收发字节。
 * 但它仍然**不需要鸿蒙设备**：socket 与 poll 在宿主机上行为一样，
 * 所以这套逻辑能在本机几毫秒验完，不必每次装机。
 *
 * 编译与运行（由 tools/test_native_server_host.py 调用）：
 *     zig cc -std=c11 -Wall -Wextra -Werror -o t native_server.c frame_codec.c test_native_server.c -lpthread
 */
#include <stdio.h>
#include <string.h>

#include "frame_codec.h"
#include "native_server.h"
#include "oc_posix_compat.h"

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

/** 连到本机端口，返回 fd（失败 -1）。 */
static int connect_to(int port) {
    const int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) {
        return -1;
    }
    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_port = htons((uint16_t)port);
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) != 0) {
        close(fd);
        return -1;
    }
    return fd;
}

/** 从 fd 精确读 n 字节（服务端的客户端版）。 */
static int read_exact(int fd, uint8_t *out, size_t n) {
    size_t off = 0;
    while (off < n) {
        const ssize_t r = read(fd, out + off, n - off);
        if (r <= 0) {
            return -1;
        }
        off += (size_t)r;
    }
    return 0;
}

/** 等统计里的某个计数涨到期望值（最多等 2 秒）。 */
static int wait_frames_in(uint64_t want) {
    OcServerStats st;
    for (int i = 0; i < 200; i++) {
        oc_server_stats(&st);
        if (st.frames_in >= want) {
            return 1;
        }
        usleep(10 * 1000);
    }
    return 0;
}

/* ---------- 测试 ---------- */

/**
 * 等 frames_out 涨到期望值（最多 2 秒）。
 *
 * **为什么需要这个**：服务端的 frames_out 是在 write 返回之后才自增的。
 * 客户端读到回包的那一刻，服务端可能还没执行到那行自增 ——
 * 于是「读到了回包」与「统计已更新」之间有一个微秒级的窗口。
 *
 * 这个窗口就是 `flutter` 的来源：2026-10-27 一次偶发失败里，
 * frames_out 读到 0（`test_native_server.c:135`），重跑就好。
 * 当时没复现出来，直到给服务端加原生日志（日志变慢）之后它变成常驻可复现。
 *
 * 修法不是放宽断言，而是**等**：统计是异步更新的，就该按异步的方式验。
 */
static int wait_frames_out(uint64_t want) {
    OcServerStats st;
    for (int i = 0; i < 200; i++) {
        oc_server_stats(&st);
        if (st.frames_out >= want) {
            return 1;
        }
        usleep(10 * 1000);
    }
    return 0;
}

static void test_start_stop(void) {
    /* port=0：让内核挑一个，验证我们能把实际端口读回来 */
    CHECK(oc_server_start(0) == 0, "start 失败");
    OcServerStats st;
    CHECK(oc_server_stats(&st) == 0, "stats 失败");
    CHECK(st.listening == 1, "listening 应为 1，实为 %d", st.listening);
    CHECK(st.port > 0 && st.port < 65536, "端口不合理: %d", st.port);
    CHECK(oc_server_running() == 1, "running 应为 1");

    /* 幂等：再 start 一次不该出问题，也不该换端口 */
    const int p1 = st.port;
    CHECK(oc_server_start(0) == 0, "重复 start 应幂等");
    oc_server_stats(&st);
    CHECK(st.port == p1, "重复 start 不应换端口: %d -> %d", p1, st.port);

    oc_server_stop();
    CHECK(oc_server_running() == 0, "stop 后 running 应为 0");
    /* 重复 stop 也不该崩 */
    oc_server_stop();
}

static void test_roundtrip_single(void) {
    CHECK(oc_server_start(0) == 0, "start 失败");
    OcServerStats st;
    oc_server_stats(&st);
    const int port = st.port;

    const int fd = connect_to(port);
    CHECK(fd >= 0, "连不上端口 %d", port);
    if (fd < 0) {
        oc_server_stop();
        return;
    }

    /* 发一帧 `[1,4]` —— 与设备上验的同一串 */
    const char *body = "[1,4]";
    uint8_t frame[64];
    size_t flen = 0;
    oc_frame_encode((const uint8_t *)body, strlen(body), frame, sizeof(frame), &flen);
    CHECK(write(fd, frame, flen) == (ssize_t)flen, "发送失败");

    /* 读回一帧：应当是 ACK:[1,4] */
    uint8_t hdr[4];
    CHECK(read_exact(fd, hdr, 4) == 0, "读长度头失败");
    const uint32_t rlen = oc_read_be32(hdr);
    CHECK(rlen == strlen("ACK:") + strlen(body), "回包长度应 %zu，实为 %u",
          strlen("ACK:") + strlen(body), rlen);

    uint8_t rbody[128];
    CHECK(read_exact(fd, rbody, rlen) == 0, "读回包体失败");
    rbody[rlen] = '\0';
    CHECK(strcmp((const char *)rbody, "ACK:[1,4]") == 0, "回包内容错: %s", rbody);

    /* 统计是异步更新的：先等，再断言（不是放宽断言，是尊重竞态） */
    CHECK(wait_frames_in(1), "frames_in 未涨到 1");
    CHECK(wait_frames_out(1), "frames_out 未涨到 1");
    oc_server_stats(&st);
    CHECK(st.frames_in >= 1, "frames_in 应 >=1，实为 %llu", (unsigned long long)st.frames_in);
    CHECK(st.frames_out >= 1, "frames_out 应 >=1，实为 %llu", (unsigned long long)st.frames_out);
    CHECK(st.bytes_in >= flen, "bytes_in 应 >= %zu，实为 %llu", flen,
          (unsigned long long)st.bytes_in);

    close(fd);
    oc_server_stop();
}

static void test_half_packet(void) {
    /*
     * 关键场景：把一帧拆成两次发。
     * TCP 不保证一次发送 = 一次接收，服务端必须靠 carry 缓冲拼回来。
     * 这是最容易写错、也最难在设备上复现的一类 bug —— 所以在这里死磕。
     */
    CHECK(oc_server_start(0) == 0, "start 失败");
    OcServerStats st;
    oc_server_stats(&st);
    const int port = st.port;

    const int fd = connect_to(port);
    CHECK(fd >= 0, "连不上");
    if (fd < 0) {
        oc_server_stop();
        return;
    }

    const char *body = "hello-half";
    uint8_t frame[64];
    size_t flen = 0;
    oc_frame_encode((const uint8_t *)body, strlen(body), frame, sizeof(frame), &flen);

    /* 先发前 3 字节：连长度头都不完整 */
    CHECK(write(fd, frame, 3) == 3, "发送前 3 字节失败");
    usleep(30 * 1000);
    /* 再发剩下的：此时服务端才该解出一帧 */
    CHECK(write(fd, frame + 3, flen - 3) == (ssize_t)(flen - 3), "发送剩余字节失败");

    uint8_t hdr[4];
    CHECK(read_exact(fd, hdr, 4) == 0, "读长度头失败");
    const uint32_t rlen = oc_read_be32(hdr);
    uint8_t rbody[128];
    CHECK(read_exact(fd, rbody, rlen) == 0, "读回包体失败");
    rbody[rlen] = '\0';
    CHECK(strcmp((const char *)rbody, "ACK:hello-half") == 0, "半包重组后回包错: %s", rbody);

    close(fd);
    oc_server_stop();
}

static void test_multi_frames_one_write(void) {
    /* 三帧塞进一次 write：服务端必须一次切出三帧、回三个 ACK */
    CHECK(oc_server_start(0) == 0, "start 失败");
    OcServerStats st;
    oc_server_stats(&st);
    const int port = st.port;

    const int fd = connect_to(port);
    CHECK(fd >= 0, "连不上");
    if (fd < 0) {
        oc_server_stop();
        return;
    }

    const char *bodies[3] = {"a", "bb", "ccc"};
    uint8_t blob[128];
    size_t off = 0;
    for (int i = 0; i < 3; i++) {
        size_t w = 0;
        oc_frame_encode((const uint8_t *)bodies[i], strlen(bodies[i]),
                        blob + off, sizeof(blob) - off, &w);
        off += w;
    }
    CHECK(write(fd, blob, off) == (ssize_t)off, "三帧一次写失败");

    const char *expect[3] = {"ACK:a", "ACK:bb", "ACK:ccc"};
    for (int i = 0; i < 3; i++) {
        uint8_t hdr[4];
        CHECK(read_exact(fd, hdr, 4) == 0, "第 %d 帧读长度头失败", i);
        const uint32_t rlen = oc_read_be32(hdr);
        uint8_t rbody[64];
        CHECK(read_exact(fd, rbody, rlen) == 0, "第 %d 帧读体失败", i);
        rbody[rlen] = '\0';
        CHECK(strcmp((const char *)rbody, expect[i]) == 0,
              "第 %d 帧应 %s，实为 %s", i, expect[i], rbody);
    }

    close(fd);
    oc_server_stop();
}

static void test_two_connections(void) {
    /* 两条连接同时在线：验证 poll 循环能同时服务，不会串话 */
    CHECK(oc_server_start(0) == 0, "start 失败");
    OcServerStats st;
    oc_server_stats(&st);
    const int port = st.port;

    const int f1 = connect_to(port);
    const int f2 = connect_to(port);
    CHECK(f1 >= 0 && f2 >= 0, "两条连接应都成功 f1=%d f2=%d", f1, f2);
    if (f1 < 0 || f2 < 0) {
        if (f1 >= 0) close(f1);
        if (f2 >= 0) close(f2);
        oc_server_stop();
        return;
    }

    uint8_t frm[64];
    size_t fl = 0;
    oc_frame_encode((const uint8_t *)"from-one", 8, frm, sizeof(frm), &fl);
    CHECK(write(f1, frm, fl) == (ssize_t)fl, "f1 发送失败");

    fl = 0;
    oc_frame_encode((const uint8_t *)"from-two", 8, frm, sizeof(frm), &fl);
    CHECK(write(f2, frm, fl) == (ssize_t)fl, "f2 发送失败");

    /* 各自读回自己的 ACK —— 顺序不重要，重要的是不串 */
    uint8_t hdr[4], body[64];
    CHECK(read_exact(f1, hdr, 4) == 0, "f1 读头失败");
    uint32_t rl = oc_read_be32(hdr);
    CHECK(read_exact(f1, body, rl) == 0, "f1 读体失败");
    body[rl] = '\0';
    CHECK(strcmp((const char *)body, "ACK:from-one") == 0, "f1 收到 %s", body);

    CHECK(read_exact(f2, hdr, 4) == 0, "f2 读头失败");
    rl = oc_read_be32(hdr);
    CHECK(read_exact(f2, body, rl) == 0, "f2 读体失败");
    body[rl] = '\0';
    CHECK(strcmp((const char *)body, "ACK:from-two") == 0, "f2 收到 %s", body);

    close(f1);
    close(f2);
    oc_server_stop();
}

static void test_stop_is_clean(void) {
    /* start → stop → start：端口可复用，不该残留 */
    CHECK(oc_server_start(0) == 0, "第一次 start 失败");
    OcServerStats a;
    oc_server_stats(&a);
    oc_server_stop();

    CHECK(oc_server_start(0) == 0, "第二次 start 失败");
    OcServerStats b;
    oc_server_stats(&b);
    CHECK(b.listening == 1, "第二次 listening 应为 1");
    CHECK(b.peers == 0, "新实例不该有残留连接，实为 %d", b.peers);
    oc_server_stop();
}


/** 发一帧、读一帧，返回回包字符串（写进 out）。 */
static int ask(int fd, const char *cmd, char *out, size_t cap) {
    uint8_t frm[256];
    size_t fl = 0;
    oc_frame_encode((const uint8_t *)cmd, strlen(cmd), frm, sizeof(frm), &fl);
    if (write(fd, frm, fl) != (ssize_t)fl) {
        return -1;
    }
    uint8_t hdr[4];
    if (read_exact(fd, hdr, 4) != 0) {
        return -2;
    }
    const uint32_t n = oc_read_be32(hdr);
    if (n >= cap) {
        return -3;
    }
    if (read_exact(fd, (uint8_t *)out, n) != 0) {
        return -4;
    }
    out[n] = '\0';
    return 0;
}

static void test_vdr_commands_over_tcp(void) {
    /*
     * 这一条把两件事连起来了：**项目的核心机制（异议状态机）** +
     * **原生 TCP 服务端**。客户端发命令，服务端真的走状态机，
     * 非法迁移真的被拒 —— 全在协议层验证，不靠读代码猜。
     */
    CHECK(oc_server_start(0) == 0, "start 失败");
    OcServerStats st;
    oc_server_stats(&st);
    const int fd = connect_to(st.port);
    CHECK(fd >= 0, "连不上");
    if (fd < 0) {
        oc_server_stop();
        return;
    }

    char reply[256];

    /* ① 初始状态 */
    CHECK(ask(fd, "STATUS", reply, sizeof(reply)) == 0, "STATUS 失败");
    CHECK(strcmp(reply, "OK:OPEN:1:0") == 0, "初始应 OK:OPEN:1:0，实为 %s", reply);

    /* ② 正常路径：VERIFY → VALIDATE → RESOLVE */
    CHECK(ask(fd, "VERIFY", reply, sizeof(reply)) == 0, "VERIFY 失败");
    CHECK(strcmp(reply, "OK:VERIFYING") == 0, "VERIFY 应 OK:VERIFYING，实为 %s", reply);

    CHECK(ask(fd, "VALIDATE", reply, sizeof(reply)) == 0, "VALIDATE 失败");
    CHECK(strcmp(reply, "OK:VALIDATED") == 0, "VALIDATE 应 OK:VALIDATED，实为 %s", reply);

    /* ③ 此时应阻断锁（severity 默认 0.8 >= 0.6） */
    CHECK(ask(fd, "STATUS", reply, sizeof(reply)) == 0, "STATUS 失败");
    CHECK(strcmp(reply, "OK:VALIDATED:3:1") == 0,
          "VALIDATED 时应阻断锁（末位 1），实为 %s", reply);

    CHECK(ask(fd, "RESOLVE", reply, sizeof(reply)) == 0, "RESOLVE 失败");
    CHECK(strcmp(reply, "OK:RESOLVED") == 0, "RESOLVE 应 OK:RESOLVED，实为 %s", reply);

    /* ④ 非法迁移：从 RESOLVED 不能回到 OPEN */
    CHECK(ask(fd, "OPEN", reply, sizeof(reply)) == 0, "OPEN 失败");
    CHECK(strcmp(reply, "ERR:1:RESOLVED") == 0,
          "RESOLVED→OPEN 应被拒，实为 %s", reply);

    /* ⑤ 不认识的命令：回落到 ACK 回显 */
    CHECK(ask(fd, "hello-not-a-command", reply, sizeof(reply)) == 0, "未知命令失败");
    CHECK(strcmp(reply, "ACK:hello-not-a-command") == 0,
          "未知命令应 ACK 回显，实为 %s", reply);

    /* ⑥ RESET 开一条新异议，且能指定严重度 */
    CHECK(ask(fd, "RESET:0.4", reply, sizeof(reply)) == 0, "RESET 失败");
    CHECK(strcmp(reply, "OK:OPEN") == 0, "RESET 应 OK:OPEN，实为 %s", reply);
    ask(fd, "VERIFY", reply, sizeof(reply));
    ask(fd, "VALIDATE", reply, sizeof(reply));
    CHECK(ask(fd, "STATUS", reply, sizeof(reply)) == 0, "STATUS 失败");
    CHECK(strcmp(reply, "OK:VALIDATED:3:0") == 0,
          "severity=0.4 不应阻断锁（末位 0），实为 %s", reply);

    close(fd);
    oc_server_stop();
}


static void test_bench_concurrent(void) {
    /*
     * 并发压测：4 条连接 × 每条 100 帧。
     * 这同时是**压力测试**与**正确性测试** —— 每条连接都校验回包内容，
     * 不是只数数量。poll 循环若在并发下有串话/丢帧，这里会挂。
     */
    OcBenchResult r;
    CHECK(oc_server_bench(4, 100, &r) == 0, "bench 返回失败");
    CHECK(r.ok == 1, "bench 报告有错误连接");
    CHECK(r.connections == 4, "应有 4 条连接，实为 %d", r.connections);
    CHECK(r.frames == 400, "应完成 400 帧往返，实为 %llu", (unsigned long long)r.frames);
    CHECK(r.bytes > 0, "字节数应大于 0");
    CHECK(r.elapsed_ns > 0, "耗时应大于 0");

    /* 打印一行，方便人眼看数量级（测试不看这个数，但值得记录） */
    const double secs = (double)r.elapsed_ns / 1e9;
    const double fps = secs > 0 ? (double)r.frames / secs : 0.0;
    printf("       bench: %d 连接 × %d 帧 = %llu 帧 / %.3fs = %.0f 帧每秒\n",
           r.connections, r.frames_per_conn, (unsigned long long)r.frames, secs, fps);

    /* 超过服务端上限时应当被夹住，而不是崩 */
    CHECK(oc_server_bench(99, 5, &r) == 0, "超上限的 bench 应仍能执行");
    CHECK(r.connections == OC_SERVER_MAX_PEERS, "应被夹到 %d，实为 %d",
          OC_SERVER_MAX_PEERS, r.connections);

    /* 参数校验 */
    CHECK(oc_server_bench(2, 0, &r) != 0, "frames=0 应被拒");
    CHECK(oc_server_bench(2, 5, NULL) != 0, "out=NULL 应被拒");
}


static void test_json_echo_is_verbatim(void) {
    /*
     * 协商协议的 Message.encode() 产出 JSON。服务端必须**原样回显** ——
     * 加任何前缀都会让对端解析失败。
     * 这条测试守的是「传输层真的是透明的」。
     */
    CHECK(oc_server_start(0) == 0, "start 失败");
    OcServerStats st;
    oc_server_stats(&st);
    const int fd = connect_to(st.port);
    CHECK(fd >= 0, "连不上");
    if (fd < 0) {
        oc_server_stop();
        return;
    }

    const char *payload = "{\"kind\":\"result\",\"sender\":\"agent_A\",\"n\":42}";
    char reply[512];
    CHECK(ask(fd, payload, reply, sizeof(reply)) == 0, "发送失败");
    CHECK(strcmp(reply, payload) == 0, "JSON 应原样回显，实为 %s", reply);

    /* 非 JSON 仍走 ACK 前缀（连通性检查用） */
    CHECK(ask(fd, "ping", reply, sizeof(reply)) == 0, "发送失败");
    CHECK(strcmp(reply, "ACK:ping") == 0, "非 JSON 应 ACK:，实为 %s", reply);

    close(fd);
    oc_server_stop();
}

int main(void) {
    printf("native_server 宿主集成测试（真起 TCP、真连、真收发）\n");

    test_start_stop();
    test_roundtrip_single();
    test_half_packet();
    test_multi_frames_one_write();
    test_two_connections();
    test_stop_is_clean();
    test_vdr_commands_over_tcp();
    test_bench_concurrent();
    test_json_echo_is_verbatim();

    printf("\n  通过 %d / 失败 %d\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}

/*
 * 原生 TCP 服务端 · 实现
 *
 * 一个 poll 循环的线程，自己持有 listen socket。
 * 收到一帧就回一帧 `ACK:<原 body>` —— 协议简单到可以在宿主机上用 nc 验。
 */
#include "native_server.h"

#include <errno.h>
#include <pthread.h>
#include <string.h>

#include "frame_codec.h"
#include "oc_dfx.h"
#include "oc_posix_compat.h"
#include "vdr_state.h"

typedef struct {
    int fd;
    /* 每条连接一条独立的异议：这样两个客户端驱动的是两个状态机，互不干扰。
     * 这是刻意的：一条连接 = 一个协商会话。 */
    oc_vdr_objection objection;
    /* 读缓冲：每次 read 落在这里，拼到 carry 上再切帧 */
    uint8_t buf[OC_SERVER_READ_CHUNK];
    /* carry：上次没切完的尾巴。TCP 不保证一次发送 = 一次接收，靠它拼接。 */
    uint8_t carry[OC_SERVER_READ_CHUNK];
    size_t carry_len;
} Peer;

static pthread_t g_thread;
static volatile int g_running = 0;
static volatile int g_stop = 0;
static int g_listen_fd = -1;
static uint16_t g_port = 0;

/* 只有一个写者（poll 线程），所以这些计数器不加锁。
 * 读方拿到的可能差一两帧 —— 用于展示足够。**这是刻意的简化。** */
static uint64_t g_accepted = 0;
static uint64_t g_frames_in = 0;
static uint64_t g_frames_out = 0;
static uint64_t g_bytes_in = 0;
static uint64_t g_bytes_out = 0;
static int g_last_error = 0;
static int g_peers = 0;

static Peer g_peer_slots[OC_SERVER_MAX_PEERS];

static void close_peer(Peer *p) {
    if (p->fd >= 0) {
        close(p->fd);
        p->fd = -1;
    }
    p->carry_len = 0;
}

/** 把一帧写回去，写不全就放弃这条连接（不缓冲发送，避免内存无限增长）。 */
static int write_all(int fd, const uint8_t *data, size_t len) {
    size_t off = 0;
    while (off < len) {
        const ssize_t n = write(fd, data + off, len - off);
        if (n <= 0) {
            if (errno == EINTR) {
                continue;
            }
            return -1;
        }
        off += (size_t)n;
    }
    return 0;
}

/** 处理一条连接上「这次读到的新字节」。 */
static void handle_bytes(Peer *p, const uint8_t *data, size_t len) {
    /* ① 先拼：carry + 新数据。空间不够就说明对端在灌垃圾，断开。 */
    if (p->carry_len + len > sizeof(p->carry)) {
        g_last_error = -11; /* ENOMEM 语义：缓冲放不下 */
        close_peer(p);
        return;
    }
    memcpy(p->carry + p->carry_len, data, len);
    p->carry_len += len;

    /* ② 切帧 */
    const uint8_t *frames[64];
    uint32_t lens[64];
    size_t consumed = 0;
    const int n = oc_frame_decode(p->carry, p->carry_len, frames, lens, 64, &consumed);
    if (n < 0) {
        /* 帧长度非法 => 字节流已错位，断开重连比继续猜安全 */
        g_last_error = n;
        OC_LOG_E(OC_TAG_SERVER, "bad frame length, closing peer: err=%d", n);
        close_peer(p);
        return;
    }

    /* ③ 逐帧回 ACK */
    uint8_t out[OC_SERVER_READ_CHUNK];
    for (int i = 0; i < n; i++) {
        g_frames_in++;
        /* 帧体当成一条命令交给异议状态机；不认识的命令回 ACK 原样返回。
         * 这样既能驱动真实状态机，也保留了「回显」这个最简单的连通性检查。 */
        char reply[256];
        size_t rlen = oc_vdr_handle_command(&p->objection,
                                            (const char *)frames[i], (size_t)lens[i],
                                            reply, sizeof(reply));
        if (rlen == 0) {
            /* 兜底：拼 "ACK:" + 原帧体 */
            static const char prefix[] = "ACK:";
            const size_t plen = sizeof(prefix) - 1;
            if (plen + lens[i] >= sizeof(reply)) {
                g_last_error = -12;
                close_peer(p);
                return;
            }
            memcpy(reply, prefix, plen);
            memcpy(reply + plen, frames[i], lens[i]);
            rlen = plen + lens[i];
        }
        OC_LOG_I(OC_TAG_SERVER, "frame in #%llu len=%u -> %s",
                 (unsigned long long)g_frames_in, lens[i], reply);
        if (OC_HEADER_BYTES + rlen > sizeof(out)) {
            g_last_error = -12; /* 单帧太大，放不进回包缓冲 */
            close_peer(p);
            return;
        }
        oc_write_be32(out, (uint32_t)rlen);
        memcpy(out + OC_HEADER_BYTES, reply, rlen);

        const size_t total = OC_HEADER_BYTES + rlen;
        if (write_all(p->fd, out, total) != 0) {
            close_peer(p);
            return;
        }
        g_frames_out++;
        g_bytes_out += total;
    }

    /* ④ 把没切完的尾巴移到 carry 开头 */
    if (consumed > 0) {
        const size_t left = p->carry_len - consumed;
        if (left > 0) {
            memmove(p->carry, p->carry + consumed, left);
        }
        p->carry_len = left;
    }
}

static void *server_main(void *arg) {
    (void)arg;
    struct pollfd fds[OC_SERVER_MAX_PEERS + 1];

    while (!g_stop) {
        int nfds = 0;
        fds[nfds].fd = g_listen_fd;
        fds[nfds].events = POLLIN;
        fds[nfds].revents = 0;
        nfds++;

        /* 把活连接排进去。peers 数组下标与 fds 下标一一对应（从 1 开始） */
        int slot_of_fd[OC_SERVER_MAX_PEERS + 1];
        for (int i = 0; i < OC_SERVER_MAX_PEERS; i++) {
            slot_of_fd[nfds] = i;
            if (g_peer_slots[i].fd >= 0) {
                fds[nfds].fd = g_peer_slots[i].fd;
                fds[nfds].events = POLLIN;
            } else {
                fds[nfds].fd = -1; /* poll 会跳过负 fd */
                fds[nfds].events = 0;
            }
            fds[nfds].revents = 0;
            nfds++;
        }

        /* 500ms 超时：这样 g_stop 能在半秒内被看到，不用自唤醒管道 */
        const int rc = poll(fds, (nfds_t)nfds, 500);
        if (rc < 0) {
            if (errno == EINTR) {
                continue;
            }
            g_last_error = errno;
            break;
        }
        if (rc == 0) {
            continue; /* 超时，回头检查 g_stop */
        }

        /* 新连接 */
        if (fds[0].revents & POLLIN) {
            struct sockaddr_in peer_addr;
            socklen_t alen = sizeof(peer_addr);
            const int cfd = accept(g_listen_fd, (struct sockaddr *)&peer_addr, &alen);
            if (cfd >= 0) {
                int placed = 0;
                for (int i = 0; i < OC_SERVER_MAX_PEERS; i++) {
                    if (g_peer_slots[i].fd < 0) {
                        g_peer_slots[i].fd = cfd;
                        g_peer_slots[i].carry_len = 0;
                        oc_vdr_init(&g_peer_slots[i].objection, "conn", 0.8);
                        g_accepted++;
                        g_peers++;
                        placed = 1;
                        OC_LOG_I(OC_TAG_SERVER, "peer accepted fd=%d peers=%d",
                                 cfd, g_peers);
                        break;
                    }
                }
                if (!placed) {
                    /* 满了：立刻关掉，不排队 */
                    close(cfd);
                    g_last_error = -13; /* EMFILE 语义：连接数已满 */
                }
            }
        }

        /* 已有连接上的数据 */
        for (int k = 1; k < nfds; k++) {
            if (!(fds[k].revents & (POLLIN | POLLHUP | POLLERR))) {
                continue;
            }
            Peer *p = &g_peer_slots[slot_of_fd[k]];
            if (p->fd < 0) {
                continue;
            }
            if (fds[k].revents & (POLLHUP | POLLERR)) {
                close_peer(p);
                g_peers--;
                continue;
            }

            const ssize_t n = read(p->fd, p->buf, sizeof(p->buf));
            if (n > 0) {
                g_bytes_in += (uint64_t)n;
                handle_bytes(p, p->buf, (size_t)n);
                if (p->fd < 0) {
                    g_peers--; /* handle_bytes 里关掉了 */
                }
            } else if (n == 0) {
                /* 对端正常关闭 */
                close_peer(p);
                g_peers--;
            } else if (errno != EINTR && errno != EAGAIN) {
                close_peer(p);
                g_peers--;
            }
        }
    }

    /* 收尾：关掉所有连接与 listen socket */
    for (int i = 0; i < OC_SERVER_MAX_PEERS; i++) {
        close_peer(&g_peer_slots[i]);
    }
    if (g_listen_fd >= 0) {
        close(g_listen_fd);
        g_listen_fd = -1;
    }
    g_peers = 0;
    g_running = 0;
    return NULL;
}

int oc_server_start(uint16_t port) {
    if (g_running) {
        return 0; /* 已在跑，幂等 */
    }
    OHCOBID_NET_INIT(); /* Windows 宿主上初始化 Winsock；POSIX 下是空操作 */

    g_listen_fd = socket(AF_INET, SOCK_STREAM, 0);
    if (g_listen_fd < 0) {
        g_last_error = errno;
        return -1;
    }

    int on = 1;
    /* SO_REUSEADDR：重启时不至于被 TIME_WAIT 卡住 */
    /* 参数类型：POSIX 要 const void*，Winsock 要 const char* —— 强转成 void* 两边都能编 */
    setsockopt(g_listen_fd, SOL_SOCKET, SO_REUSEADDR, (const void *)&on, (socklen_t)sizeof(on));

    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK); /* 只监听 127.0.0.1：本轮不做对外暴露 */
    addr.sin_port = htons(port);

    if (bind(g_listen_fd, (struct sockaddr *)&addr, sizeof(addr)) != 0) {
        g_last_error = errno;
        close(g_listen_fd);
        g_listen_fd = -1;
        return -1;
    }
    if (listen(g_listen_fd, OC_SERVER_MAX_PEERS) != 0) {
        g_last_error = errno;
        close(g_listen_fd);
        g_listen_fd = -1;
        return -1;
    }

    /* 取实际端口（调用方传 0 时由内核分配） */
    struct sockaddr_in bound;
    socklen_t blen = sizeof(bound);
    if (getsockname(g_listen_fd, (struct sockaddr *)&bound, &blen) == 0) {
        g_port = ntohs(bound.sin_port);
    } else {
        g_port = port;
    }

    for (int i = 0; i < OC_SERVER_MAX_PEERS; i++) {
        g_peer_slots[i].fd = -1;
        g_peer_slots[i].carry_len = 0;
    }
    g_stop = 0;
    g_running = 1;

    OC_LOG_I(OC_TAG_SERVER, "listening on 127.0.0.1:%d", (int)g_port);

    if (pthread_create(&g_thread, NULL, server_main, NULL) != 0) {
        g_running = 0;
        close(g_listen_fd);
        g_listen_fd = -1;
        return -1;
    }
    return 0;
}

void oc_server_stop(void) {
    if (!g_running) {
        return;
    }
    g_stop = 1;
    /* 线程最长 500ms 后看到 g_stop（poll 超时） */
    pthread_join(g_thread, NULL);
    g_running = 0;
    OC_LOG_I(OC_TAG_SERVER, "stopped (accepted=%llu frames=%llu/%llu)",
             (unsigned long long)g_accepted, (unsigned long long)g_frames_in,
             (unsigned long long)g_frames_out);
}

int oc_server_stats(OcServerStats *out) {
    if (out == NULL) {
        return -1;
    }
    out->listening = g_running;
    out->port = (int)g_port;
    out->accepted = g_accepted;
    out->frames_in = g_frames_in;
    out->frames_out = g_frames_out;
    out->bytes_in = g_bytes_in;
    out->bytes_out = g_bytes_out;
    out->peers = g_peers;
    out->last_error = g_last_error;
    return 0;
}

int oc_server_running(void) {
    return g_running;
}

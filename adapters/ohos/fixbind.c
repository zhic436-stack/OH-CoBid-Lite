/*
 * LD_PRELOAD shim for the QEMU L3 CoAP investigation (openEuler Embedded DSoftBus 3.1).
 *
 * Measured symptom (2026-09-15): one client StartDiscovery makes the UDP layer
 * report 12 successful sends, the loopback counters grow by exactly 12, and
 * eth0 tx packets do not move at all. The discovery requests leave via lo.
 *
 * Tracing this process found the mechanism: the CoAP client endpoint is bound
 * correctly (local address 192.168.10.3:5684, SO_BINDTODEVICE=eth0) and is then
 * *connected* to 0.0.0.0:5684. A datagram destined for 0.0.0.0 means "this
 * host", so every discovery request is routed through loopback and can never
 * reach the peer. The bind/setsockopt/connect/send cycle repeats twelve times
 * per discovery round.
 *
 * This shim therefore rewrites the destination of outgoing IPv4 UDP traffic
 * aimed at 0.0.0.0 into the subnet broadcast address, and enables SO_BROADCAST
 * so the kernel accepts a broadcast destination. Every rewrite is logged, so
 * the log is also the evidence that the shim fired.
 *
 * Build: build_shim_zig.ps1
 * Use  : LD_PRELOAD=/root/fixbind.so softbus_server_main > /tmp/softbus_server.log 2>&1 &
 *        FIXBIND_BCAST=192.168.10.255 overrides the default broadcast address.
 *
 * This is a workaround for an upstream interface-selection bug, not a fix of
 * DSoftBus itself: it is loaded per process and changes nothing on disk.
 */

#define _GNU_SOURCE
#include <arpa/inet.h>
#include <dlfcn.h>
#include <net/if.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/types.h>
#include <unistd.h>

#ifndef SO_BINDTODEVICE
#define SO_BINDTODEVICE 25
#endif

/* QEMU node pair lives on 192.168.10.0/24; override with FIXBIND_BCAST. */
#define DEFAULT_BROADCAST "192.168.10.255"

static int (*g_real_setsockopt)(int, int, int, const void *, socklen_t) = NULL;
static int (*g_real_bind)(int, const struct sockaddr *, socklen_t) = NULL;
static ssize_t (*g_real_sendto)(int, const void *, size_t, int, const struct sockaddr *, socklen_t) = NULL;
static ssize_t (*g_real_sendmsg)(int, const struct msghdr *, int) = NULL;
static ssize_t (*g_real_send)(int, const void *, size_t, int) = NULL;
static int (*g_real_getpeername)(int, struct sockaddr *, socklen_t *) = NULL;
static int (*g_real_connect)(int, const struct sockaddr *, socklen_t) = NULL;

static void Trace(const char *what, int fd, const char *detail)
{
    fprintf(stderr, "[fixbind] %s fd=%d %s\n", what, fd, detail == NULL ? "" : detail);
    fflush(stderr);
}

static const char *Describe(const struct sockaddr *addr, char *buffer, size_t size);

/* A connected UDP socket passes no destination to send/sendmsg, so the peer has
 * to be queried to make replies visible in the trace. */
static void TracePeer(const char *what, int fd)
{
    struct sockaddr_in peer;
    socklen_t len = sizeof(peer);
    char detail[128];
    if (g_real_getpeername == NULL) {
        g_real_getpeername = dlsym(RTLD_NEXT, "getpeername");
        if (g_real_getpeername == NULL) {
            return;
        }
    }
    if (g_real_getpeername(fd, (struct sockaddr *)&peer, &len) != 0) {
        return;
    }
    Trace(what, fd, Describe((const struct sockaddr *)&peer, detail, sizeof(detail)));
}

static const char *Describe(const struct sockaddr *addr, char *buffer, size_t size)
{
    if (addr == NULL) {
        return "null";
    }
    if (addr->sa_family == AF_INET) {
        const struct sockaddr_in *in = (const struct sockaddr_in *)addr;
        char ip[32];
        (void)inet_ntop(AF_INET, &in->sin_addr, ip, sizeof(ip));
        snprintf(buffer, size, "inet %s:%u", ip, (unsigned int)ntohs(in->sin_port));
        return buffer;
    }
    snprintf(buffer, size, "family=%d", (int)addr->sa_family);
    return buffer;
}

static uint32_t BroadcastAddress(void)
{
    const char *configured = getenv("FIXBIND_BCAST");
    struct in_addr parsed;
    if (configured != NULL && inet_pton(AF_INET, configured, &parsed) == 1) {
        return parsed.s_addr;
    }
    return inet_addr(DEFAULT_BROADCAST);
}

/* Rewrite an "unspecified" IPv4 destination (0.0.0.0) to the subnet broadcast.
 * Returns 1 when the address was rewritten. */
static int RedirectUnspecified(int fd, struct sockaddr_in *in)
{
    int one = 1;
    if (in->sin_addr.s_addr != htonl(INADDR_ANY) || in->sin_port == 0) {
        return 0;
    }
    in->sin_addr.s_addr = BroadcastAddress();
    (void)g_real_setsockopt(fd, SOL_SOCKET, SO_BROADCAST, &one, sizeof(one));
    return 1;
}

int setsockopt(int fd, int level, int optname, const void *optval, socklen_t optlen)
{
    if (g_real_setsockopt == NULL) {
        g_real_setsockopt = dlsym(RTLD_NEXT, "setsockopt");
    }
    if (level == SOL_SOCKET && optname == SO_BINDTODEVICE && optval != NULL) {
        char detail[128];
        snprintf(detail, sizeof(detail), "SO_BINDTODEVICE=%s", (const char *)optval);
        Trace("setsockopt", fd, detail);
    }
    return g_real_setsockopt(fd, level, optname, optval, optlen);
}

int bind(int fd, const struct sockaddr *addr, socklen_t len)
{
    char detail[128];
    if (g_real_bind == NULL) {
        g_real_bind = dlsym(RTLD_NEXT, "bind");
    }
    if (addr != NULL && addr->sa_family == AF_INET) {
        Trace("bind", fd, Describe(addr, detail, sizeof(detail)));
    }
    return g_real_bind(fd, addr, len);
}

int connect(int fd, const struct sockaddr *addr, socklen_t len)
{
    char detail[128];
    if (g_real_connect == NULL) {
        g_real_connect = dlsym(RTLD_NEXT, "connect");
    }
    if (addr != NULL && addr->sa_family == AF_INET) {
        struct sockaddr_in rewritten = *(const struct sockaddr_in *)addr;
        if (RedirectUnspecified(fd, &rewritten)) {
            Trace("connect-rewrite", fd,
                Describe((const struct sockaddr *)&rewritten, detail, sizeof(detail)));
            return g_real_connect(fd, (const struct sockaddr *)&rewritten, sizeof(rewritten));
        }
        Trace("connect", fd, Describe(addr, detail, sizeof(detail)));
    }
    return g_real_connect(fd, addr, len);
}

ssize_t sendmsg(int fd, const struct msghdr *msg, int flags)
{
    char detail[160];
    if (g_real_sendmsg == NULL) {
        g_real_sendmsg = dlsym(RTLD_NEXT, "sendmsg");
    }
    if (msg != NULL && msg->msg_name != NULL &&
        (size_t)msg->msg_namelen >= sizeof(struct sockaddr_in) &&
        ((const struct sockaddr *)msg->msg_name)->sa_family == AF_INET) {
        struct sockaddr_in rewritten;
        memcpy(&rewritten, msg->msg_name, sizeof(rewritten));
        if (RedirectUnspecified(fd, &rewritten)) {
            struct msghdr copy = *msg;
            copy.msg_name = &rewritten;
            copy.msg_namelen = sizeof(rewritten);
            Trace("sendmsg-rewrite", fd,
                Describe((const struct sockaddr *)&rewritten, detail, sizeof(detail)));
            return g_real_sendmsg(fd, &copy, flags);
        }
        Trace("sendmsg", fd, Describe((const struct sockaddr *)msg->msg_name, detail, sizeof(detail)));
    } else {
        TracePeer("sendmsg-peer", fd);
    }
    return g_real_sendmsg(fd, msg, flags);
}

ssize_t send(int fd, const void *buf, size_t len, int flags)
{
    if (g_real_send == NULL) {
        g_real_send = dlsym(RTLD_NEXT, "send");
    }
    TracePeer("send-peer", fd);
    return g_real_send(fd, buf, len, flags);
}

ssize_t sendto(int fd, const void *buf, size_t len, int flags, const struct sockaddr *dest, socklen_t destLen)
{
    char detail[160];
    if (g_real_sendto == NULL) {
        g_real_sendto = dlsym(RTLD_NEXT, "sendto");
    }
    if (dest != NULL && dest->sa_family == AF_INET) {
        struct sockaddr_in rewritten = *(const struct sockaddr_in *)dest;
        if (RedirectUnspecified(fd, &rewritten)) {
            Trace("sendto-rewrite", fd,
                Describe((const struct sockaddr *)&rewritten, detail, sizeof(detail)));
            return g_real_sendto(fd, buf, len, flags,
                (const struct sockaddr *)&rewritten, sizeof(rewritten));
        }
        char where[128];
        snprintf(detail, sizeof(detail), "-> %s len=%u",
            Describe(dest, where, sizeof(where)), (unsigned int)len);
        Trace("sendto", fd, detail);
    }
    return g_real_sendto(fd, buf, len, flags, dest, destLen);
}

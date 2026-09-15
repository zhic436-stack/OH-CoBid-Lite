/*
 * Minimal UDP broadcast probe for the QEMU L3 investigation.
 *
 * DSoftBus CoAP discovery sends a NON-confirmable CoAP request to the subnet
 * broadcast address (see components/nstackx/.../coap_discover.c:
 * CoapPostServiceDiscover -> GetIfBroadcastIp -> CoapSendRequest). When
 * DEVICE_FOUND never fires, the first question is whether a UDP broadcast
 * crosses the QEMU "-netdev socket" link at all, and this program answers
 * exactly that and nothing else.
 *
 *   bcast_probe listen <port> <seconds>
 *   bcast_probe send <dst-ip> <port> [text]
 */

#include <arpa/inet.h>
#include <errno.h>
#include <linux/if_ether.h>
#include <linux/if_packet.h>
#include <net/if.h>
#include <netinet/in.h>
#include <netinet/ip.h>
#include <netinet/udp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

#define SNIFF_IFACE "eth0"

static int DoListen(int port, int seconds)
{
    int fd;
    int on = 1;
    struct sockaddr_in addr;
    struct timeval timeout = { 1, 0 };

    fd = socket(AF_INET, SOCK_DGRAM, 0);
    if (fd < 0) {
        printf("LISTEN_SOCKET_FAIL errno=%d\n", errno);
        return 1;
    }
    (void)setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &on, sizeof(on));
    (void)setsockopt(fd, SOL_SOCKET, SO_BROADCAST, &on, sizeof(on));
    (void)setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));

    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_ANY);
    addr.sin_port = htons((unsigned short)port);
    if (bind(fd, (struct sockaddr *)&addr, sizeof(addr)) != 0) {
        printf("LISTEN_BIND_FAIL port=%d errno=%d\n", port, errno);
        close(fd);
        return 1;
    }

    printf("LISTEN_OK port=%d seconds=%d\n", port, seconds);
    int received = 0;
    for (int elapsed = 0; elapsed < seconds; elapsed++) {
        char buf[512];
        struct sockaddr_in from;
        socklen_t fromLen = sizeof(from);
        ssize_t n = recvfrom(fd, buf, sizeof(buf) - 1, 0, (struct sockaddr *)&from, &fromLen);
        if (n < 0) {
            continue;
        }
        buf[n] = '\0';
        received++;
        printf("RECV from=%s:%u len=%d data=%s\n",
            inet_ntoa(from.sin_addr), (unsigned int)ntohs(from.sin_port), (int)n, buf);
    }
    printf("LISTEN_DONE received=%d\n", received);
    close(fd);
    return 0;
}

static int DoSend(const char *dst, int port, const char *text)
{
    int fd;
    int on = 1;
    struct sockaddr_in addr;

    fd = socket(AF_INET, SOCK_DGRAM, 0);
    if (fd < 0) {
        printf("SEND_SOCKET_FAIL errno=%d\n", errno);
        return 1;
    }
    /* Without SO_BROADCAST the kernel refuses a broadcast destination with EACCES. */
    if (setsockopt(fd, SOL_SOCKET, SO_BROADCAST, &on, sizeof(on)) != 0) {
        printf("SEND_BROADCAST_OPT_FAIL errno=%d\n", errno);
    }

    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_port = htons((unsigned short)port);
    if (inet_pton(AF_INET, dst, &addr.sin_addr) != 1) {
        printf("SEND_BAD_ADDR dst=%s\n", dst);
        close(fd);
        return 2;
    }

    ssize_t n = sendto(fd, text, strlen(text) + 1, 0, (struct sockaddr *)&addr, sizeof(addr));
    printf("SEND dst=%s port=%d result=%d errno=%d\n", dst, port, (int)n, errno);
    close(fd);
    return n < 0 ? 1 : 0;
}


/*
 * Raw-socket packet view. When discovery reports success but nothing arrives,
 * the only way to stop guessing is to look at what actually goes on the wire.
 * Prints every UDP datagram on eth0 with its real source/destination.
 */
static int DoSniff(int seconds)
{
    int fd;
    struct sockaddr_ll sll;
    struct timeval timeout = { 1, 0 };

    fd = socket(AF_PACKET, SOCK_RAW, htons(ETH_P_IP));
    if (fd < 0) {
        printf("SNIFF_SOCKET_FAIL errno=%d\n", errno);
        return 1;
    }
    memset(&sll, 0, sizeof(sll));
    sll.sll_family = AF_PACKET;
    sll.sll_protocol = htons(ETH_P_IP);
    sll.sll_ifindex = (int)if_nametoindex(SNIFF_IFACE);
    if (sll.sll_ifindex == 0 || bind(fd, (struct sockaddr *)&sll, sizeof(sll)) != 0) {
        printf("SNIFF_BIND_FAIL iface=%s errno=%d\n", SNIFF_IFACE, errno);
        close(fd);
        return 1;
    }
    (void)setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));
    printf("SNIFF_OK iface=%s seconds=%d\n", SNIFF_IFACE, seconds);

    int packets = 0;
    int udpPackets = 0;
    for (int elapsed = 0; elapsed < seconds; elapsed++) {
        unsigned char buf[2048];
        ssize_t n = recv(fd, buf, sizeof(buf), 0);
        if (n < (ssize_t)(sizeof(struct iphdr) + sizeof(struct udphdr))) {
            continue;
        }
        packets++;
        struct iphdr *ip = (struct iphdr *)buf;
        if (ip->protocol != IPPROTO_UDP) {
            continue;
        }
        int ipHeaderLen = ip->ihl * 4;
        struct udphdr *udp = (struct udphdr *)(buf + ipHeaderLen);
        struct in_addr srcAddr = { ip->saddr };
        struct in_addr dstAddr = { ip->daddr };
        char src[32];
        char dst[32];
        (void)inet_ntop(AF_INET, &srcAddr, src, sizeof(src));
        (void)inet_ntop(AF_INET, &dstAddr, dst, sizeof(dst));
        udpPackets++;
        printf("PKT udp src=%s:%u dst=%s:%u len=%u\n", src,
            (unsigned int)ntohs(udp->source), dst,
            (unsigned int)ntohs(udp->dest), (unsigned int)ntohs(udp->len));
    }
    printf("SNIFF_DONE packets=%d udp=%d\n", packets, udpPackets);
    close(fd);
    return 0;
}
int main(int argc, char **argv)
{
    setbuf(stdout, NULL);
    if (argc >= 3 && strcmp(argv[1], "sniff") == 0) {
        return DoSniff(atoi(argv[2]));
    }
    if (argc >= 4 && strcmp(argv[1], "listen") == 0) {
        return DoListen(atoi(argv[2]), atoi(argv[3]));
    }
    if (argc >= 4 && strcmp(argv[1], "send") == 0) {
        return DoSend(argv[2], atoi(argv[3]), argc >= 5 ? argv[4] : "OHCOBID_BCAST");
    }
    printf("usage: %s listen <port> <seconds> | send <dst-ip> <port> [text] | sniff <seconds>\n", argv[0]);
    return 2;
}

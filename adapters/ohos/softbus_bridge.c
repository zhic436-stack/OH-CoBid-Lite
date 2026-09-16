/*
 * Device-side bridge: DSoftBus <-> the Python TCP bridge protocol.
 *
 * The Python side (src/ohcobid/transport/dsoftbus.py) has been complete and
 * unit-tested for a long time, but nothing on a device ever spoke its protocol.
 * This is that missing half, written against the openEuler Embedded SDK that is
 * actually installed in the image (the same includes softbus_probe.c proves out),
 * instead of the guessed header paths in dsoftbus_gateway.c.
 *
 * Implemented now:  hello, discover  -> devices
 * Not yet:          send            -> answers send_ok{ok:false} on purpose, so
 *                                    the Python side counts a drop instead of
 *                                    believing a message was delivered.
 *
 * trusted is always false for now. CoAP discovery only proves a device is
 * *visible*; claiming trusted without a real trust check is exactly the mistake
 * documented in dsoftbus.py, so this bridge stays on the safe side until the
 * deviceauth group check is wired in.
 *
 * Usage: softbus_bridge <tcp-port> <seconds>       TCP listener (needs host->guest IP reachability)
 *        softbus_bridge <char-device> <seconds>    virtio-serial port, e.g. /dev/vport0p1
 *
 * The character-device form is the one that works under QEMU here: -netdev user
 * hostfwd cannot deliver to this guest (see L3-REPORT section 17), while
 * -chardev socket + virtserialport splices the host TCP socket straight onto the
 * guest device with no IP stack involved.
 */

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

#include "discovery_service.h"
#include "session.h"
#include "softbus_bus_center.h"

#define PACKAGE_NAME "ohcobid_bridge"
#define LOCAL_SESSION_NAME "ohcobid_session"
#define DEFAULT_CAPABILITY "osdCapability"
#define SUBSCRIBE_ID 123
#define MAX_DEVICES 16
#define MAX_FRAME (256 * 1024)

typedef struct {
    char network_id[64];
    char device_name[64];
    char ip[32];
    unsigned short port;
    int device_type;
} DeviceEntry;

static DeviceEntry g_devices[MAX_DEVICES];
static int g_device_count;

static void Log(const char *message)
{
    printf("%s\n", message);
    fflush(stdout);
}

static void OnDeviceFound(const DeviceInfo *device)
{
    if (device == NULL || g_device_count >= MAX_DEVICES) {
        return;
    }
    for (int i = 0; i < g_device_count; i++) {
        if (strncmp(g_devices[i].network_id, device->devId, sizeof(g_devices[i].network_id) - 1) == 0) {
            return;
        }
    }
    DeviceEntry *entry = &g_devices[g_device_count];
    memset(entry, 0, sizeof(*entry));
    strncpy(entry->network_id, device->devId, sizeof(entry->network_id) - 1);
    strncpy(entry->device_name, device->devName, sizeof(entry->device_name) - 1);
    entry->device_type = (int)device->devType;
    for (unsigned int i = 0; i < device->addrNum; i++) {
        if (device->addr[i].type == CONNECTION_ADDR_ETH || device->addr[i].type == CONNECTION_ADDR_WLAN) {
            strncpy(entry->ip, device->addr[i].info.ip.ip, sizeof(entry->ip) - 1);
            entry->port = (unsigned short)device->addr[i].info.ip.port;
            break;
        }
    }
    g_device_count++;
    printf("DEVICE_FOUND networkId=%s deviceName=%s deviceTypeId=%d ip=%s port=%u\n",
        entry->network_id, entry->device_name, entry->device_type, entry->ip,
        (unsigned int)entry->port);
    fflush(stdout);
}

static void OnDiscoverySuccess(int subscribe_id)
{
    printf("DISCOVERY_OK id=%d\n", subscribe_id);
    fflush(stdout);
}

static void OnDiscoveryFail(int subscribe_id, DiscoveryFailReason reason)
{
    printf("DISCOVERY_FAIL id=%d reason=%d\n", subscribe_id, (int)reason);
    fflush(stdout);
}

/* DSoftBus dereferences these callbacks; a zeroed struct makes CreateSessionServer
 * fail with -998 and the publish/discovery path crash. softbus_probe.c always had
 * real callbacks, so mirror it instead of passing empty ones. */
static void OnPublishSuccess(int publish_id)
{
    printf("PUBLISH_OK id=%d\n", publish_id);
    fflush(stdout);
}

static void OnPublishFail(int publish_id, PublishFailReason reason)
{
    printf("PUBLISH_FAIL id=%d reason=%d\n", publish_id, (int)reason);
    fflush(stdout);
}

static int OnSessionOpened(int session_id, int result)
{
    printf("SESSION_OPENED id=%d result=%d\n", session_id, result);
    fflush(stdout);
    return result;
}

static void OnSessionClosed(int session_id)
{
    printf("SESSION_CLOSED id=%d\n", session_id);
    fflush(stdout);
}

static void OnBytesReceived(int session_id, const void *data, unsigned int data_len)
{
    (void)data;
    printf("RECEIVED id=%d len=%u\n", session_id, data_len);
    fflush(stdout);
}

static void OnMessageReceived(int session_id, const void *data, unsigned int data_len)
{
    OnBytesReceived(session_id, data, data_len);
}

static int StartBus(void)
{
    const ISessionListener listener = {
        .OnSessionOpened = OnSessionOpened,
        .OnSessionClosed = OnSessionClosed,
        .OnBytesReceived = OnBytesReceived,
        .OnMessageReceived = OnMessageReceived,
    };
    PublishInfo publish = {
        .publishId = SUBSCRIBE_ID,
        .mode = DISCOVER_MODE_PASSIVE,
        .medium = COAP,
        .freq = LOW,
        .capability = DEFAULT_CAPABILITY,
    };
    IPublishCallback publishCallback = {
        .OnPublishSuccess = OnPublishSuccess,
        .OnPublishFail = OnPublishFail,
    };
    SubscribeInfo subscribe = {
        .subscribeId = SUBSCRIBE_ID,
        .mode = DISCOVER_MODE_ACTIVE,
        .medium = COAP,
        .freq = LOW,
        .isSameAccount = false,
        .isWakeRemote = false,
        .capability = DEFAULT_CAPABILITY,
    };
    IDiscoveryCallback discoveryCallback = {
        .OnDeviceFound = OnDeviceFound,
        .OnDiscoverFailed = OnDiscoveryFail,
        .OnDiscoverySuccess = OnDiscoverySuccess,
    };
    int ret = CreateSessionServer(PACKAGE_NAME, LOCAL_SESSION_NAME, &listener);
    printf("SESSION_SERVER result=%d\n", ret);
    ret = PublishService(PACKAGE_NAME, &publish, &publishCallback);
    printf("PUBLISH_REQUEST result=%d\n", ret);
    ret = StartDiscovery(PACKAGE_NAME, &subscribe, &discoveryCallback);
    printf("DISCOVERY_REQUEST result=%d\n", ret);
    fflush(stdout);
    return ret;
}

/* --- bridge protocol -------------------------------------------------- */

/* This was recv()/send(). On a socket those are right, but the character-device
 * channel (/dev/ttyS0, the QEMU pci-serial path) is not a socket: recv() fails
 * with ENOTSOCK and returns -1 immediately, so the framed loop could never read a
 * byte - no data ever crossed, and with the EOF-tolerant retry above the failure
 * was invisible (measured: guest UART rx=229 while the bridge log stayed empty).
 * read()/write() are equivalent to recv()/send(..., 0) on sockets and correct on
 * character devices, so one implementation now serves both. */
static int ReadFully(int fd, void *buffer, size_t length)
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

static int WriteFully(int fd, const void *buffer, size_t length)
{
    size_t done = 0;
    while (done < length) {
        ssize_t n = write(fd, (const char *)buffer + done, length - done);
        if (n <= 0) {
            return -1;
        }
        done += (size_t)n;
    }
    return 0;
}

static int SendFrame(int fd, const char *payload)
{
    unsigned int length = (unsigned int)strlen(payload);
    unsigned char header[4];
    header[0] = (unsigned char)((length >> 24) & 0xFF);
    header[1] = (unsigned char)((length >> 16) & 0xFF);
    header[2] = (unsigned char)((length >> 8) & 0xFF);
    header[3] = (unsigned char)(length & 0xFF);
    if (WriteFully(fd, header, sizeof(header)) != 0) {
        return -1;
    }
    return WriteFully(fd, payload, length);
}

/* Minimal extraction: the bridge only needs top-level string scalars, and the
 * framing already guarantees the payload is one complete JSON object. */
static int JsonStringField(const char *json, const char *field, char *out, size_t cap)
{
    /* Tolerate whitespace after the colon: the host used to serialise with
     * json.dumps' default separators ("kind": "hello"), which never matched the
     * literal marker and turned every frame into BRIDGE_KIND_MISSING while the
     * transport itself was perfectly healthy. */
    char marker[64];
    (void)snprintf(marker, sizeof(marker), "\"%s\":", field);
    const char *start = strstr(json, marker);
    if (start == NULL) {
        return -1;
    }
    start += strlen(marker);
    while (*start == ' ' || *start == '\t') {
        start++;
    }
    if (*start != '"') {
        return -1;
    }
    start++;
    const char *end = strchr(start, '"');
    if (end == NULL || (size_t)(end - start) >= cap) {
        return -1;
    }
    (void)memcpy(out, start, (size_t)(end - start));
    out[end - start] = '\0';
    return 0;
}

static void HandleDiscover(int fd)
{
    char frame[MAX_FRAME];
    size_t used = (size_t)snprintf(frame, sizeof(frame), "{\"kind\":\"devices\",\"devices\":[");
    for (int i = 0; i < g_device_count && used < sizeof(frame) - 512; i++) {
        const DeviceEntry *entry = &g_devices[i];
        used += (size_t)snprintf(frame + used, sizeof(frame) - used,
            "%s{\"device_id\":\"%s\",\"device_name\":\"%s\",\"device_type\":%d,"
            "\"network_id\":\"%s\",\"trusted\":false}",
            i == 0 ? "" : ",", entry->network_id, entry->device_name,
            entry->device_type, entry->network_id);
    }
    (void)snprintf(frame + used, sizeof(frame) - used, "]}");
    printf("BRIDGE_DISCOVER devices=%d\n", g_device_count);
    fflush(stdout);
    (void)SendFrame(fd, frame);
}

static void HandleSend(int fd, const char *json)
{
    char message_id[96];
    if (JsonStringField(json, "message_id", message_id, sizeof(message_id)) != 0) {
        (void)strncpy(message_id, "unknown", sizeof(message_id) - 1);
    }
    /* Sessions are not wired up yet; reporting ok=false keeps the Python side's
     * broadcast_drops accounting honest instead of silently losing messages. */
    char reply[256];
    (void)snprintf(reply, sizeof(reply),
        "{\"kind\":\"send_ok\",\"message_id\":\"%s\",\"ok\":false}", message_id);
    printf("BRIDGE_SEND_UNSUPPORTED message_id=%s\n", message_id);
    fflush(stdout);
    (void)SendFrame(fd, reply);
}

static void ServeClient(int fd, int deadline)
{
    char payload[MAX_FRAME];
    for (;;) {
        if (time(NULL) >= deadline) {
            return;
        }
        unsigned char header[4];
        if (ReadFully(fd, header, sizeof(header)) != 0) {
            /* A QEMU socket chardev reports EOF/hangup on the tty whenever no host
             * client is attached. That is not a reason to tear the bridge down: wait
             * for the real client instead of exiting on the first empty read.
             * Still log the first failure, otherwise a permanently broken read path
             * hides behind this retry (that is exactly how the recv()-on-tty bug
             * survived a whole round). */
            static int readErrorLogged = 0;
            if (!readErrorLogged) {
                printf("BRIDGE_READ_ERROR errno=%d\n", errno);
                fflush(stdout);
                readErrorLogged = 1;
            }
            if (time(NULL) >= deadline) {
                return;
            }
            usleep(100000);
            continue;
        }
        unsigned int length = ((unsigned int)header[0] << 24) | ((unsigned int)header[1] << 16) |
                              ((unsigned int)header[2] << 8) | (unsigned int)header[3];
        if (length == 0 || length >= sizeof(payload)) {
            Log("BRIDGE_FRAME_INVALID");
            return;
        }
        if (ReadFully(fd, payload, length) != 0) {
            if (time(NULL) >= deadline) {
                return;
            }
            usleep(100000);
            continue;
        }
        payload[length] = '\0';
        char kind[32] = { 0 };
        if (JsonStringField(payload, "kind", kind, sizeof(kind)) != 0) {
            Log("BRIDGE_KIND_MISSING");
            continue;
        }
        if (strcmp(kind, "hello") == 0) {
            Log("BRIDGE_HELLO");
        } else if (strcmp(kind, "discover") == 0) {
            HandleDiscover(fd);
        } else if (strcmp(kind, "send") == 0) {
            HandleSend(fd, payload);
        } else {
            printf("BRIDGE_UNKNOWN kind=%s\n", kind);
            fflush(stdout);
        }
    }
}

int main(int argc, char **argv)
{
    setbuf(stdout, NULL);
    if (argc < 3) {
        printf("usage: %s <tcp-port> <seconds>\n", argv[0]);
        return 2;
    }
    int port = atoi(argv[1]);
    int seconds = atoi(argv[2]);
    if (seconds < 5) {
        seconds = 5;
    }
    int deadline = (int)time(NULL) + seconds;
    int isDevicePath = (argv[1][0] == '/');

    if (StartBus() != 0) {
        Log("BRIDGE_BUS_START_FAILED");
    }

    if (isDevicePath) {
        /* virtio-serial port: one long-lived byte stream, no accept loop. */
        int fd = open(argv[1], O_RDWR);
        if (fd < 0) {
            printf("BRIDGE_OPEN_FAILED path=%s errno=%d\n", argv[1], errno);
            return 1;
        }
        /* A pci-serial port is a tty: without raw mode the line discipline would
         * rewrite newlines and buffer input line-wise, corrupting the frames. */
        if (isatty(fd)) {
            struct termios options;
            if (tcgetattr(fd, &options) == 0) {
                cfmakeraw(&options);
                int rc = tcsetattr(fd, TCSANOW, &options);
                printf("BRIDGE_RAW_MODE path=%s tcsetattr=%d errno=%d\n", argv[1], rc, errno);
                /* Reading the flags back matters: if ICANON survived, the kernel
                 * keeps received bytes in the line-discipline buffer until a
                 * newline arrives, so read() never returns even though the UART
                 * rx counter climbs (measured: rx=228 with an empty bridge log). */
                struct termios check;
                if (tcgetattr(fd, &check) == 0) {
                    printf("BRIDGE_TERMIOS icanon=%d echo=%d isig=%d vmin=%d vtime=%d\n",
                        (check.c_lflag & ICANON) ? 1 : 0,
                        (check.c_lflag & ECHO) ? 1 : 0,
                        (check.c_lflag & ISIG) ? 1 : 0,
                        check.c_cc[VMIN], check.c_cc[VTIME]);
                }
            } else {
                printf("BRIDGE_TCGETATTR_FAILED path=%s errno=%d\n", argv[1], errno);
            }
        }
        printf("BRIDGE_CHANNEL path=%s seconds=%d\n", argv[1], seconds);
        fflush(stdout);
        ServeClient(fd, deadline);
        close(fd);
        StopDiscovery(PACKAGE_NAME, SUBSCRIBE_ID);
        UnPublishService(PACKAGE_NAME, SUBSCRIBE_ID);
        RemoveSessionServer(PACKAGE_NAME, LOCAL_SESSION_NAME);
        printf("BRIDGE_DONE devices=%d\n", g_device_count);
        return 0;
    }

    int server = socket(AF_INET, SOCK_STREAM, 0);
    int on = 1;
    (void)setsockopt(server, SOL_SOCKET, SO_REUSEADDR, &on, sizeof(on));
    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_ANY);
    addr.sin_port = htons((unsigned short)port);
    if (bind(server, (struct sockaddr *)&addr, sizeof(addr)) != 0 || listen(server, 4) != 0) {
        printf("BRIDGE_LISTEN_FAILED port=%d errno=%d\n", port, errno);
        return 1;
    }
    printf("BRIDGE_LISTEN port=%d seconds=%d\n", port, seconds);

    struct timeval timeout = { 2, 0 };
    (void)setsockopt(server, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));
    while (time(NULL) < deadline) {
        int client = accept(server, NULL, NULL);
        if (client < 0) {
            continue;
        }
        Log("BRIDGE_CLIENT_CONNECTED");
        ServeClient(client, deadline);
        close(client);
        Log("BRIDGE_CLIENT_CLOSED");
    }
    StopDiscovery(PACKAGE_NAME, SUBSCRIBE_ID);
    UnPublishService(PACKAGE_NAME, SUBSCRIBE_ID);
    RemoveSessionServer(PACKAGE_NAME, LOCAL_SESSION_NAME);
    printf("BRIDGE_DONE devices=%d\n", g_device_count);
    close(server);
    return 0;
}

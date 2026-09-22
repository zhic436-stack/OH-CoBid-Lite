/*
 * Device-side bridge: DSoftBus <-> the Python TCP bridge protocol.
 *
 * The Python side (src/ohcobid/transport/dsoftbus.py) has been complete and
 * unit-tested for a long time, but nothing on a device ever spoke its protocol.
 * This is that missing half, written against the openEuler Embedded SDK that is
 * actually installed in the image (the same includes softbus_probe.c proves out),
 * instead of the guessed header paths in dsoftbus_gateway.c.
 *
 * Implemented now:  hello, discover -> devices, send -> DSoftBus SendBytes,
 *                   and DSoftBus callbacks -> framed recv replies. Concurrent
 *                   callback writes are serialised before entering virtio-serial.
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
#include <pthread.h>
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

/* --- peer session state ------------------------------------------------------
 * The bridge used to be a one-way reflector: "send" was a stub that always
 * answered ok=false, so no message could leave this node. These globals hold the
 * DSoftBus session to the peer (so HandleSend can put real bytes on the bus) and
 * the Python-side channel fd (so OnBytesReceived can hand received bytes back up).
 * The session primitives are the ones softbus_probe.c already proved working in L3
 * (JoinLNN -> OpenSession -> SendBytes, plus OnBytesReceived on the listener). */
static int g_channel_fd = -1;
/* DSoftBus invokes receive callbacks from its worker threads.  Each callback
 * emits a length-prefixed frame to the one virtio serial stream, which makes
 * header+body atomicity a protocol requirement, not an optimisation. */
static pthread_mutex_t g_channel_write_lock = PTHREAD_MUTEX_INITIALIZER;
static volatile int g_session_id = -1;
/* The session we opened ourselves. OnSessionOpened fires for inbound sessions too, and
 * letting those overwrite the id made each side send on the session the PEER had opened
 * (measured 2026-09-16: node1 opened id=1 but sent on session=2). Sends use this. */
static volatile int g_outbound_session = -1;
static volatile int g_join_done;
static volatile int g_join_result = -1;
static char g_peer_network_id[NETWORK_ID_BUF_LEN];
static ConnectionAddr g_peer_addr;
static int g_peer_configured;
static int SendFrame(int fd, const char *payload);

/* Same values softbus_probe.c uses: the session name and group must match on both
 * ends or OpenSession cannot find the peer's session server. */
#define TARGET_SESSION_NAME "ohcobid_session"
#define DEFAULT_GROUP "ohcobid_group"
#define PEER_WAIT_SECONDS 30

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
    if (result == 0) {
        g_session_id = session_id;
    }
    printf("SESSION_OPENED id=%d result=%d outbound=%d\n", session_id, result, g_outbound_session);
    fflush(stdout);
    return result;
}

static void OnSessionClosed(int session_id)
{
    printf("SESSION_CLOSED id=%d\n", session_id);
    fflush(stdout);
}

/* Forward whatever arrived on the bus to the Python side as a recv frame:
 *   {"kind":"recv","from":"peer","message":<raw payload>}
 * The payload is inserted verbatim, so the peer must send a JSON value - the Python
 * protocol sends the message object, which is exactly that. */
static void OnBytesReceived(int session_id, const void *data, unsigned int data_len)
{
    /* CALLBACK_ENTER is deliberately the first statement. It separates two cases
     * that used to look identical in the logs:
     *   ENTER=0                      -> DSoftBus never dispatched to us at all
     *   ENTER>0 and BODY=skip        -> we entered, but our own body bailed out
     * It is named CALLBACK_ENTER rather than RECEIVED because that is what it is:
     * entering the callback, not receiving a payload. (Value-preserving rename of
     * the counter the criteria were registered with -- no run has happened yet.) */
    printf("CALLBACK_ENTER id=%d len=%u\n", session_id, data_len);
    fflush(stdout);
    if (g_channel_fd < 0 || data == NULL || data_len == 0) {
        printf("CALLBACK_BODY result=skip channel=%d len=%u\n", g_channel_fd, data_len);
        fflush(stdout);
        return;
    }
    /* Boundary hygiene for the receive edge, kept even though the sender no longer
     * NUL-terminates: a peer may legitimately be softbus_probe, a third node, or a
     * different language, and none of them may cost us a byte here. The raw DSoftBus
     * length is never rewritten -- only the length we forward -- and the trim is
     * logged so the evidence survives instead of being silently absorbed. */
    unsigned int raw_len = data_len;
    int trim_nul = 0;
    if (((const unsigned char *)data)[data_len - 1] == '\0') {
        data_len--;
        trim_nul = 1;
    }
    if (data_len == 0) {
        printf("CALLBACK_BODY result=skip channel=%d len=%u raw_len=%u trim_nul=%d\n",
            g_channel_fd, data_len, raw_len, trim_nul);
        fflush(stdout);
        return;
    }
    char *frame = (char *)malloc((size_t)data_len + 128);
    if (frame == NULL) {
        return;
    }
    int used = snprintf(frame, (size_t)data_len + 128,
        "{\"kind\":\"recv\",\"from\":\"peer\",\"message\":");
    if (used < 0) {
        free(frame);
        return;
    }
    memcpy(frame + used, data, data_len);
    used += (int)data_len;
    frame[used++] = '}';
    frame[used] = '\0';
    printf("CALLBACK_BODY result=ok frame_bytes=%d raw_len=%u normalized_len=%u trim_nul=%d\n",
        used, raw_len, data_len, trim_nul);
    fflush(stdout);
    /* The return value used to be discarded, which made two very different
     * failures indistinguishable in the logs:
     *   result=0  -> the bytes left this process. If the host still reports
     *                nothing, the frame was lost after the tty (host parser,
     *                timing, or a competing writer).
     *   result=-1 -> our own write() failed (bad fd, closed tty, short write).
     * errno is only meaningful when the write failed, so it is reported as 0 on
     * success instead of leaking whatever errno happened to be left behind. */
    int forwarded = SendFrame(g_channel_fd, frame);
    printf("TTY_FORWARD_ATTEMPT fd=%d bytes=%d result=%d errno=%d\n",
        g_channel_fd, used, forwarded, forwarded == 0 ? 0 : errno);
    fflush(stdout);
    free(frame);
}

static void OnMessageReceived(int session_id, const void *data, unsigned int data_len)
{
    OnBytesReceived(session_id, data, data_len);
}

/* JoinLNN's callback: the peer's networkId is what OpenSession needs. */
static void OnJoinResult(ConnectionAddr *addr, const char *network_id, int32_t result)
{
    (void)addr;
    if (network_id != NULL) {
        strncpy(g_peer_network_id, network_id, sizeof(g_peer_network_id) - 1);
        g_peer_network_id[sizeof(g_peer_network_id) - 1] = '\0';
    }
    g_join_result = (int)result;
    g_join_done = 1;
    printf("JOIN_DONE networkId=%s result=%d\n", g_peer_network_id, g_join_result);
    fflush(stdout);
}

/* Lifetime matters here, and it is the one thing softbus_probe got for free:
 * DSoftBus keeps the pointer we hand to CreateSessionServer and dereferences it
 * from its own threads long after we return. probe's listener lives in main()
 * (alive for the whole process); the bridge's used to live in StartBus frame, so it was already recycled stack by the time the first inbound byte
 * arrived -- which is exactly the observed asymmetry: OnSessionOpened fired
 * (called while the frame was alive), OnBytesReceived never did.
 * Make it file-scope static so it outlives every caller. */
static const ISessionListener g_listener = {
    .OnSessionOpened = OnSessionOpened,
    .OnSessionClosed = OnSessionClosed,
    .OnBytesReceived = OnBytesReceived,
    .OnMessageReceived = OnMessageReceived,
};

/* Same lifetime rule as g_listener above, applied to EVERY struct we hand to
 * DSoftBus. The two callbacks are the must-fix class (DSoftBus keeps the
 * pointer and invokes them asynchronously from its own threads). The two info
 * structs are kept here defensively: this image is an openEuler DSoftBus
 * compatibility stack, and we have no evidence that it copies them during the
 * call, so we do not assume it does. Cost of hoisting: zero. */
static PublishInfo g_publish = {
    .publishId = SUBSCRIBE_ID,
    .mode = DISCOVER_MODE_PASSIVE,
    .medium = COAP,
    .freq = LOW,
    .capability = DEFAULT_CAPABILITY,
};
static IPublishCallback g_publishCallback = {
    .OnPublishSuccess = OnPublishSuccess,
    .OnPublishFail = OnPublishFail,
};
static SubscribeInfo g_subscribe = {
    .subscribeId = SUBSCRIBE_ID,
    .mode = DISCOVER_MODE_ACTIVE,
    .medium = COAP,
    .freq = LOW,
    .isSameAccount = false,
    .isWakeRemote = false,
    .capability = DEFAULT_CAPABILITY,
};
static IDiscoveryCallback g_discoveryCallback = {
    .OnDeviceFound = OnDeviceFound,
    .OnDiscoverFailed = OnDiscoveryFail,
    .OnDiscoverySuccess = OnDiscoverySuccess,
};

/* The build id is passed as a BARE TOKEN (-DBRIDGE_BUILD_ID=<sha>), not as a
 * quoted string: embedding literal quotes through PowerShell -> native exe is
 * fragile and silently strips them. Stringify it in C instead. */
#ifndef BRIDGE_BUILD_ID
#define BRIDGE_BUILD_ID nogit
#endif
#define BRIDGE_ID_STR2(x) #x
#define BRIDGE_ID_STR(x) BRIDGE_ID_STR2(x)
#define BRIDGE_BUILD_ID_STR BRIDGE_ID_STR(BRIDGE_BUILD_ID)

static int StartBus(void)
{
    /* Identify exactly which build is running, on the FIRST line of the guest log.
     * We lost time to "I thought I was testing A but was deploying B": the harness
     * pushes a prebuilt bin/softbus_bridge, so a source edit without a rebuild
     * silently re-runs the OLD binary.
     * The id is the SOURCE revision (git short sha), injected by the build script.
     * It is deliberately NOT __DATE__/__TIME__: this toolchain builds with
     * -Werror -Wdate-time, because a timestamp makes the binary non-reproducible.
     * The revision is what we actually need to distinguish. */
    printf("BRIDGE_BUILD_ID=%s listener=static buffer=static probes=CALLBACK_ENTER,CALLBACK_BODY\n", BRIDGE_BUILD_ID_STR);
    fflush(stdout);
    int ret = CreateSessionServer(PACKAGE_NAME, LOCAL_SESSION_NAME, &g_listener);
    printf("SESSION_SERVER result=%d\n", ret);
    ret = PublishService(PACKAGE_NAME, &g_publish, &g_publishCallback);
    printf("PUBLISH_REQUEST result=%d\n", ret);
    ret = StartDiscovery(PACKAGE_NAME, &g_subscribe, &g_discoveryCallback);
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
    int result = 0;
    if (pthread_mutex_lock(&g_channel_write_lock) != 0) {
        return -1;
    }
    if (WriteFully(fd, header, sizeof(header)) != 0 ||
        WriteFully(fd, payload, length) != 0) {
        result = -1;
    }
    (void)pthread_mutex_unlock(&g_channel_write_lock);
    return result;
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

/* Copy the raw text of a top-level JSON object value verbatim (e.g. the value of
 * "message"). JsonStringField only handles string scalars, and the protocol sends
 * the message as an object, so the substring up to its matching brace is needed. */
static int JsonObjectField(const char *json, const char *field, char *out, size_t cap)
{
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
    if (*start != '{') {
        return -1;
    }
    int depth = 0;
    int in_string = 0;
    size_t used = 0;
    for (const char *p = start; *p != '\0'; p++) {
        char c = *p;
        if (in_string) {
            if (c == '\\' && p[1] != '\0') {
                if (used + 1 < cap) { out[used++] = c; }
                p++;
                c = *p;
            } else if (c == '"') {
                in_string = 0;
            }
        } else if (c == '"') {
            in_string = 1;
        } else if (c == '{') {
            depth++;
        } else if (c == '}') {
            depth--;
            if (depth == 0) {
                if (used + 1 < cap) { out[used++] = c; out[used] = '\0'; return 0; }
                return -1;
            }
        }
        if (used + 1 < cap) { out[used++] = c; }
    }
    return -1;
}

/* Bring up (once) the DSoftBus session to the peer, reusing the exact sequence that
 * softbus_probe.c proved in L3: JoinLNN by IP -> OnJoinResult gives the peer's
 * networkId -> OpenSession -> the listener's OnSessionOpened stores the session id. */
static int OpenPeerSession(void)
{
    if (g_outbound_session >= 0) {
        return 0;
    }
    int join_ret = JoinLNN(PACKAGE_NAME, &g_peer_addr, OnJoinResult);
    printf("BRIDGE_JOIN_REQUEST ip=%s result=%d\n", g_peer_addr.info.ip.ip, join_ret);
    fflush(stdout);
    if (join_ret != 0) {
        g_join_done = 1;
    }
    for (int waited = 0; waited < PEER_WAIT_SECONDS && !g_join_done; waited++) {
        sleep(1);
    }
    if (!(g_join_done && g_join_result == 0)) {
        printf("BRIDGE_JOIN_FAILED result=%d\n", g_join_result);
        fflush(stdout);
        return -1;
    }
    SessionAttribute attr = {0};
    attr.dataType = TYPE_BYTES;
    attr.linkTypeNum = 1;
    attr.linkType[0] = LINK_TYPE_WIFI_WLAN_2G;
    attr.attr.streamAttr.streamType = RAW_STREAM;
    int sid = OpenSession(LOCAL_SESSION_NAME, TARGET_SESSION_NAME,
        g_peer_network_id, DEFAULT_GROUP, &attr);
    printf("BRIDGE_OPEN_SESSION id=%d peer=%s\n", sid, g_peer_network_id);
    fflush(stdout);
    if (sid >= 0) {
        g_outbound_session = sid;
    }
    /* Wait for the open callback for OUR session before sending. Sending right after
     * OpenSession returns answers -10992 because the session is not confirmed yet
     * (measured 2026-09-16: SEND ran before "SESSION_OPENED id=2 outbound=2" arrived).
     * softbus_probe waits on the callback for the same reason. */
    for (int waited = 0; waited < 15 && g_session_id != g_outbound_session; waited++) {
        sleep(1);
    }
    if (g_session_id != g_outbound_session) {
        printf("BRIDGE_SESSION_NOT_CONFIRMED outbound=%d last=%d\n",
            g_outbound_session, g_session_id);
        fflush(stdout);
    }
    return g_outbound_session < 0 ? -1 : 0;
}

static void ReplySendOk(int fd, const char *message_id, int ok)
{
    char reply[256];
    (void)snprintf(reply, sizeof(reply),
        "{\"kind\":\"send_ok\",\"message_id\":\"%s\",\"ok\":%s}",
        message_id, ok ? "true" : "false");
    (void)SendFrame(fd, reply);
}

static void HandleSend(int fd, const char *json)
{
    char message_id[96];
    if (JsonStringField(json, "message_id", message_id, sizeof(message_id)) != 0) {
        (void)strncpy(message_id, "unknown", sizeof(message_id) - 1);
    }
    /* ok=false is reported honestly whenever the message cannot be put on the bus,
     * so the Python side's drop accounting stays truthful instead of silently
     * losing messages (that is what the old stub did). */
    if (!g_peer_configured) {
        printf("BRIDGE_SEND_NO_PEER message_id=%s\n", message_id);
        fflush(stdout);
        ReplySendOk(fd, message_id, 0);
        return;
    }
    /* Ownership: DSoftBus is handed this pointer and may read it on its own
     * thread after SendBytes() returns. Freeing it right after the call (what
     * this used to do) hands the bus an already-freed heap block. static storage
     * duration keeps it alive for the whole process; the send path is
     * single-threaded today, so a single buffer cannot be clobbered.
     * NOTE (architecture): this is the short-term 2-node fix only. With three
     * nodes / concurrent agents a shared buffer would interleave payloads, so the
     * long-term shape is Agent -> send queue -> worker -> SendBytes. That worker
     * is the same one we need for the non-blocking receive path. */
    static char payload[MAX_FRAME];
    if (JsonObjectField(json, "message", payload, MAX_FRAME) != 0) {
        printf("BRIDGE_SEND_NO_MESSAGE message_id=%s\n", message_id);
        fflush(stdout);
        ReplySendOk(fd, message_id, 0);
        return;
    }
    if (OpenPeerSession() != 0) {
        ReplySendOk(fd, message_id, 0);
        return;
    }
    /* SendBytes takes a byte-stream length, not a C-string length. The old `+ 1`
     * put the terminator on the wire as protocol data: the peer copied that NUL
     * into its own tty frame, where SendFrame's strlen() stopped one byte early,
     * dropped the closing brace, and handed the host a complete, self-consistent,
     * unparseable frame (2026-09-16). Every byte the bus sees must be payload the
     * peer can parse. */
    unsigned int payload_len = (unsigned int)strlen(payload);
    int ret = SendBytes(g_outbound_session, payload, payload_len);
    printf("BRIDGE_SEND message_id=%s payload_len=%u result=%d session=%d\n",
        message_id, payload_len, ret, g_outbound_session);
    fflush(stdout);
    ReplySendOk(fd, message_id, ret == 0);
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
    /* Optional peer address (argv[3] = peer IP, argv[4] = port, default 5684).
     * Without it the bridge stays a pure reflector and refuses every send. */
    if (argc >= 4) {
        memset(&g_peer_addr, 0, sizeof(g_peer_addr));
        g_peer_addr.type = CONNECTION_ADDR_ETH;
        (void)strncpy(g_peer_addr.info.ip.ip, argv[3], sizeof(g_peer_addr.info.ip.ip) - 1);
        g_peer_addr.info.ip.port = (argc >= 5) ? (uint16_t)atoi(argv[4]) : 5684;
        g_peer_configured = 1;
        printf("PEER ip=%s port=%u\n", g_peer_addr.info.ip.ip, g_peer_addr.info.ip.port);
    }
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
        g_channel_fd = fd;   /* OnBytesReceived hands bus traffic back up this channel */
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
        g_channel_fd = client;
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

/*
 * Non-interactive DSoftBus probe for the openEuler Embedded QEMU L3 test.
 * It publishes a service, discovers a peer, joins the peer to the LNN, opens
 * a session, sends one byte message, and prints machine-checkable markers.
 */

#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "discovery_service.h"
#include "session.h"
#include "softbus_bus_center.h"

#define PACKAGE_NAME "ohcobid_probe"
#define LOCAL_SESSION_NAME "ohcobid_session"
#define TARGET_SESSION_NAME "ohcobid_session"
#define DEFAULT_GROUP "ohcobid_group"
#define DEFAULT_CAPABILITY "osdCapability"
#define DEFAULT_ID 123
#define WAIT_SECONDS 20
/*
 * Window length used by the plain (no-argument) client path. A/B testing showed
 * that "both nodes alive for 20s" never yields DEVICE_FOUND while "both alive
 * for 120s" always does, so the wait has to be settable to find the boundary:
 *   softbus_probe wait <seconds>
 */
static int g_client_wait_seconds = WAIT_SECONDS;
/* Server-mode lifetime; settable so both modes can be compared at one length.
 * Assigned in main(), after SERVER_WAIT_SECONDS is in scope. */
static int g_server_wait_seconds = 0;
/*
 * The passive side has to outlive the active side's JoinLNN + OpenSession
 * sequence. Twenty seconds was not enough: the probe removed its own session
 * server before the peer got there and OpenSession failed with -1.
 */
#define SERVER_WAIT_SECONDS 120

static volatile int g_found;
static volatile int g_join_done;
static volatile int g_join_result = -1;
static volatile int g_session_id = -1;
static volatile int g_sent;
static volatile int g_received;
static char g_peer_network_id[NETWORK_ID_BUF_LEN];
static ConnectionAddr g_peer_addr;
static bool g_addr_valid;
static bool g_direct_peer;
static bool g_server_mode;
static const char g_payload[] = "OHCOBID_L3_PROBE";

static void OnPublishSuccess(int publish_id)
{
    printf("PUBLISH_OK id=%d\n", publish_id);
}

static void OnPublishFail(int publish_id, PublishFailReason reason)
{
    printf("PUBLISH_FAIL id=%d reason=%d\n", publish_id, (int)reason);
}

static void OnDeviceFound(const DeviceInfo *device)
{
    printf("DEVICE_FOUND networkId=%s deviceName=%s deviceTypeId=%u addrs=%u\n",
        device->devId, device->devName, (unsigned int)device->devType, device->addrNum);
    /*
     * Print every advertised address. hichain needs the peer ETH ip/port for
     * connectParams, and DSoftBus advertises an auth port per link type, so the
     * port must come from discovery instead of being guessed.
     */
    for (unsigned int i = 0; i < device->addrNum; i++) {
        if (device->addr[i].type == CONNECTION_ADDR_ETH || device->addr[i].type == CONNECTION_ADDR_WLAN) {
            printf("DEVICE_ADDR index=%u type=%d ip=%s port=%u\n", i,
                (int)device->addr[i].type, device->addr[i].info.ip.ip,
                (unsigned int)device->addr[i].info.ip.port);
        } else {
            printf("DEVICE_ADDR index=%u type=%d\n", i, (int)device->addr[i].type);
        }
    }
    if (!g_found && device->addrNum > 0) {
        strncpy(g_peer_network_id, device->devId, sizeof(g_peer_network_id) - 1);
        g_peer_network_id[sizeof(g_peer_network_id) - 1] = '\0';
        g_peer_addr = device->addr[0];
        /* Prefer the wired address: this QEMU pair has no WLAN/BLE adapter. */
        for (unsigned int i = 0; i < device->addrNum; i++) {
            if (device->addr[i].type == CONNECTION_ADDR_ETH) {
                g_peer_addr = device->addr[i];
                break;
            }
        }
        g_addr_valid = true;
        g_found = 1;
    }
}

static void OnDiscoverySuccess(int subscribe_id)
{
    printf("DISCOVERY_OK id=%d\n", subscribe_id);
}

static void OnDiscoveryFail(int subscribe_id, DiscoveryFailReason reason)
{
    printf("DISCOVERY_FAIL id=%d reason=%d\n", subscribe_id, (int)reason);
}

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
}

static int OnSessionOpened(int session_id, int result)
{
    if (result == 0) {
        g_session_id = session_id;
    }
    printf("SESSION_OPENED id=%d result=%d\n", session_id, result);
    return result;
}

static void OnSessionClosed(int session_id)
{
    printf("SESSION_CLOSED id=%d\n", session_id);
}

static void OnBytesReceived(int session_id, const void *data, unsigned int data_len)
{
    g_received = 1;
    printf("RECEIVED id=%d len=%u payload=%.*s\n",
        session_id, data_len, (int)data_len, (const char *)data);
}

static void OnMessageReceived(int session_id, const void *data, unsigned int data_len)
{
    OnBytesReceived(session_id, data, data_len);
}

static int PublishProbe(void)
{
    PublishInfo info = {
        .publishId = DEFAULT_ID,
        .mode = DISCOVER_MODE_PASSIVE,
        .medium = COAP,
        .freq = LOW,
        .capability = DEFAULT_CAPABILITY,
        .capabilityData = NULL,
        .dataLen = 0,
    };
    IPublishCallback callback = {
        .OnPublishSuccess = OnPublishSuccess,
        .OnPublishFail = OnPublishFail,
    };
    return PublishService(PACKAGE_NAME, &info, &callback);
}

static int DiscoverProbe(void)
{
    SubscribeInfo info = {
        .subscribeId = DEFAULT_ID,
        .mode = DISCOVER_MODE_ACTIVE,
        .medium = COAP,
        .freq = LOW,
        .isSameAccount = false,
        .isWakeRemote = false,
        .capability = DEFAULT_CAPABILITY,
        .capabilityData = NULL,
        .dataLen = 0,
    };
    IDiscoveryCallback callback = {
        .OnDeviceFound = OnDeviceFound,
        .OnDiscoverFailed = OnDiscoveryFail,
        .OnDiscoverySuccess = OnDiscoverySuccess,
    };
    return StartDiscovery(PACKAGE_NAME, &info, &callback);
}

int main(int argc, char **argv)
{
    int ret;
    int waited = 0;
    const ISessionListener listener = {
        .OnSessionOpened = OnSessionOpened,
        .OnSessionClosed = OnSessionClosed,
        .OnBytesReceived = OnBytesReceived,
        .OnMessageReceived = OnMessageReceived,
    };

    setbuf(stdout, NULL);
    if (argc >= 3 && strcmp(argv[1], "wait") == 0) {
        /* Plain client path with an explicit lifetime, for window-boundary tests. */
        g_client_wait_seconds = atoi(argv[2]);
        if (g_client_wait_seconds < 5) {
            g_client_wait_seconds = 5;
        }
        printf("WAIT_MODE seconds=%d\n", g_client_wait_seconds);
    } else if (argc >= 2 && strcmp(argv[1], "server") == 0) {
        /* Stay up as the passive session server side.
         * An optional lifetime makes server mode and plain mode comparable at the
         * same window length, which is what separates "mode matters" from
         * "lifetime matters":  softbus_probe server 20 */
        g_server_mode = 1;
        g_server_wait_seconds = (argc >= 3) ? atoi(argv[2]) : SERVER_WAIT_SECONDS;
        if (g_server_wait_seconds < 5) {
            g_server_wait_seconds = 5;
        }
    } else if (argc >= 2) {
        memset(&g_peer_addr, 0, sizeof(g_peer_addr));
        g_peer_addr.type = CONNECTION_ADDR_ETH;
        strncpy(g_peer_addr.info.ip.ip, argv[1], sizeof(g_peer_addr.info.ip.ip) - 1);
        g_peer_addr.info.ip.port = (argc >= 3) ? (uint16_t)atoi(argv[2]) : 5684;
        g_addr_valid = true;
        g_direct_peer = true;
        printf("DIRECT_PEER ip=%s port=%u\n", g_peer_addr.info.ip.ip, g_peer_addr.info.ip.port);
    }
    ret = CreateSessionServer(PACKAGE_NAME, LOCAL_SESSION_NAME, &listener);
    printf("SESSION_SERVER result=%d\n", ret);
    ret = PublishProbe();
    printf("PUBLISH_REQUEST result=%d\n", ret);
    ret = DiscoverProbe();
    printf("DISCOVERY_REQUEST result=%d\n", ret);

    if (g_server_mode) {
        printf("SERVER_MODE wait=%d\n", g_server_wait_seconds);
        for (waited = 0; waited < g_server_wait_seconds; waited++) {
            if (g_session_id >= 0 && g_received) {
                break;
            }
            sleep(1);
        }
    } else if (g_direct_peer) {
        int join_ret = JoinLNN(PACKAGE_NAME, &g_peer_addr, OnJoinResult);
        printf("JOIN_REQUEST ip=%s networkId=%s result=%d\n",
            g_peer_addr.info.ip.ip, g_peer_network_id, join_ret);
        if (join_ret != 0) {
            g_join_done = 1;
        }
        for (waited = 0; waited < WAIT_SECONDS && !g_join_done; waited++) {
            sleep(1);
        }
        if (g_join_done && g_join_result == 0) {
            SessionAttribute attr = {0};
            attr.dataType = TYPE_BYTES;
            attr.linkTypeNum = 1;
            attr.linkType[0] = LINK_TYPE_WIFI_WLAN_2G;
            attr.attr.streamAttr.streamType = RAW_STREAM;
            int sid = OpenSession(LOCAL_SESSION_NAME, TARGET_SESSION_NAME,
                g_peer_network_id, DEFAULT_GROUP, &attr);
            printf("OPEN_SESSION id=%d peer=%s\n", sid, g_peer_network_id);
            for (waited = 0; waited < WAIT_SECONDS && g_session_id < 0; waited++) {
                sleep(1);
            }
        }
    } else {
        /* g_session_id starts at -1, so "!g_session_id" is false on entry and the
         * loop body never ran: the probe fell straight through to StopDiscovery /
         * UnPublishService / RemoveSessionServer and exited within milliseconds.
         * Every plain-mode discovery failure (A x11, W45/W60/W90/W120) measured
         * that bug rather than DSoftBus behaviour. */
        while (waited < g_client_wait_seconds && g_session_id < 0) {
            if (g_addr_valid && !g_join_done) {
                int join_ret = JoinLNN(PACKAGE_NAME, &g_peer_addr, OnJoinResult);
                printf("JOIN_REQUEST ip=%s networkId=%s result=%d\n",
                    g_peer_addr.info.ip.ip, g_peer_network_id, join_ret);
                if (join_ret != 0) {
                    g_join_done = 1;
                }
            }
            if (g_found && g_join_done && g_session_id < 0) {
                SessionAttribute attr = {0};
                attr.dataType = TYPE_BYTES;
                attr.linkTypeNum = 1;
                attr.linkType[0] = LINK_TYPE_WIFI_WLAN_2G;
                attr.attr.streamAttr.streamType = RAW_STREAM;
                int sid = OpenSession(LOCAL_SESSION_NAME, TARGET_SESSION_NAME,
                    g_peer_network_id, DEFAULT_GROUP, &attr);
                printf("OPEN_SESSION id=%d peer=%s\n", sid, g_peer_network_id);
            }
            sleep(1);
            waited++;
        }
    }

    if (g_session_id >= 0 && !g_sent) {
        ret = SendBytes(g_session_id, g_payload, (unsigned int)strlen(g_payload) + 1);
        g_sent = (ret == 0);
        printf("SEND_%s id=%d len=%u result=%d\n",
            g_sent ? "OK" : "FAIL", g_session_id,
            (unsigned int)strlen(g_payload) + 1, ret);
        sleep(2);
    }

    printf("RESULT found=%d joined=%d join_result=%d session=%d sent=%d received=%d\n",
        g_found, g_join_done, g_join_result, g_session_id, g_sent, g_received);

    if (g_session_id >= 0) {
        CloseSession(g_session_id);
    }
    StopDiscovery(PACKAGE_NAME, DEFAULT_ID);
    UnPublishService(PACKAGE_NAME, DEFAULT_ID);
    RemoveSessionServer(PACKAGE_NAME, LOCAL_SESSION_NAME);
    return 0;
}

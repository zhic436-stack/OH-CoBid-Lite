/*
 * Minimal non-interactive hichain pairing helper for the QEMU L3 test.
 * Host mode creates a public peer-to-peer group and prints GROUP_ID.
 * Join mode requests membership in that group using a fixed test PIN.
 */

#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "device_auth.h"
#include "parameter.h"

#define APP_ID "ohcobid_pair"
#define GROUP_NAME "dsoftbus"
#define PIN_CODE "123456"
#define UDID_LEN 65
#define GROUP_ID_LEN 65
#define JSON_LEN 1024

static const DeviceGroupManager *g_gm;
static char g_udid[UDID_LEN];
static char g_group_id[GROUP_ID_LEN];
static volatile int g_finished;
static volatile int g_create_finished;
static volatile int g_join_finished;
static volatile int g_operation;
static volatile int g_result = -1;

static char *JsonString(const char *key, const char *value)
{
    char *out = malloc(JSON_LEN);
    if (out != NULL) {
        snprintf(out, JSON_LEN, "{\"%s\":\"%s\"}", key, value);
    }
    return out;
}

static int ExtractString(const char *json, const char *key, char *out, size_t cap)
{
    char marker[96];
    snprintf(marker, sizeof(marker), "\"%s\":\"", key);
    const char *start = strstr(json, marker);
    if (start == NULL) {
        return -1;
    }
    start += strlen(marker);
    const char *end = strchr(start, '"');
    if (end == NULL || (size_t)(end - start) >= cap) {
        return -1;
    }
    memcpy(out, start, (size_t)(end - start));
    out[end - start] = '\0';
    return 0;
}

static char *OnRequest(int64_t request_id, int operation_code, const char *request_params)
{
    (void)request_params;
    if (operation_code != MEMBER_JOIN) {
        return NULL;
    }
    char *out = malloc(JSON_LEN);
    if (out == NULL) {
        return NULL;
    }
    snprintf(out, JSON_LEN,
        "{\"confirmation\":%d,\"pinCode\":\"%s\",\"deviceId\":\"%s\"}",
        REQUEST_ACCEPTED, PIN_CODE, g_udid);
    printf("PAIR_REQUEST requestId=%lld\n", (long long)request_id);
    return out;
}

static void OnFinish(int64_t request_id, int operation_code, const char *return_data)
{
    printf("PAIR_FINISH requestId=%lld operation=%d data=%s\n",
        (long long)request_id, operation_code, return_data == NULL ? "" : return_data);
    g_operation = operation_code;
    g_result = 0;
    g_finished = 1;
    if (operation_code == GROUP_CREATE) {
        g_create_finished = 1;
    }
    if (operation_code == MEMBER_JOIN) {
        g_join_finished = 1;
    }
    if (operation_code == GROUP_CREATE && return_data != NULL) {
        (void)ExtractString(return_data, "groupId", g_group_id, sizeof(g_group_id));
    }
}

static void OnError(int64_t request_id, int operation_code, int error_code, const char *error_return)
{
    printf("PAIR_ERROR requestId=%lld operation=%d error=%d data=%s\n",
        (long long)request_id, operation_code, error_code,
        error_return == NULL ? "" : error_return);
    g_operation = operation_code;
    g_result = error_code;
    g_finished = 1;
    if (operation_code == GROUP_CREATE) {
        g_create_finished = 1;
    }
    if (operation_code == MEMBER_JOIN) {
        g_join_finished = 1;
    }
}

static const DeviceAuthCallback g_callback = {
    .onRequest = OnRequest,
    .onFinish = OnFinish,
    .onError = OnError,
};

static int InitPairing(void)
{
    int ret = GetDevUdid(g_udid, sizeof(g_udid));
    if (ret != 0) {
        printf("GET_UDID_FAIL result=%d\n", ret);
        return ret;
    }
    ret = InitDeviceAuthService();
    if (ret != 0) {
        printf("AUTH_INIT_FAIL result=%d\n", ret);
        return ret;
    }
    g_gm = GetGmInstance();
    if (g_gm == NULL) {
        printf("AUTH_GM_FAIL\n");
        return -1;
    }
    ret = g_gm->regCallback(APP_ID, &g_callback);
    if (ret != 0) {
        printf("AUTH_CALLBACK_FAIL result=%d\n", ret);
        return ret;
    }
    printf("AUTH_INIT_OK udid=%s\n", g_udid);
    return 0;
}

static int CreateLocalGroup(void)
{
    char params[JSON_LEN];
    snprintf(params, sizeof(params),
        "{\"groupType\":%d,\"deviceId\":\"%s\",\"groupName\":\"%s\","
        "\"userType\":0,\"groupVisibility\":%d,\"expireTime\":%d}",
        PEER_TO_PEER_GROUP, g_udid, GROUP_NAME,
        GROUP_VISIBILITY_PUBLIC, EXPIRE_TIME_MAX);
    int ret = g_gm->createGroup(ANY_OS_ACCOUNT, 1, APP_ID, params);
    printf("GROUP_CREATE_REQUEST result=%d\n", ret);
    return ret;
}

static int LoadLocalGroup(void)
{
    char params[JSON_LEN];
    char *group_vec = NULL;
    uint32_t group_num = 0;
    snprintf(params, sizeof(params),
        "{\"groupType\":%d,\"groupName\":\"%s\",\"groupVisibility\":%d}",
        PEER_TO_PEER_GROUP, GROUP_NAME, GROUP_VISIBILITY_PUBLIC);
    int ret = g_gm->getGroupInfo(ANY_OS_ACCOUNT, APP_ID, params, &group_vec, &group_num);
    printf("GROUP_QUERY result=%d num=%u\n", ret, group_num);
    if (ret == 0 && group_num > 0 && group_vec != NULL) {
        ret = ExtractString(group_vec, "groupId", g_group_id, sizeof(g_group_id));
        g_gm->destroyInfo(&group_vec);
        return ret;
    }
    return -1;
}

static int JoinGroup(const char *host_group_id, const char *host_ip, const char *host_port)
{
    char params[JSON_LEN * 2];
    /*
     * connectParams itself is a JSON document that has to be carried as a JSON
     * string value, so every inner quote must be backslash-escaped. The
     * unescaped form produced invalid JSON and made the server reject the
     * request with HC_ERR_JSON_FAIL (8193) before any network activity.
     */
    snprintf(params, sizeof(params),
        "{\"groupId\":\"%s\",\"groupType\":%d,\"pinCode\":\"%s\","
        "\"deviceId\":\"%s\",\"groupName\":\"%s\",\"isAdmin\":false,"
        "\"connectParams\":\"{\\\"ETH_IP\\\":\\\"%s\\\",\\\"ETH_PORT\\\":%s}\"}",
        host_group_id, PEER_TO_PEER_GROUP, PIN_CODE,
        g_udid, GROUP_NAME, host_ip, host_port);
    printf("MEMBER_JOIN_PARAMS %s\n", params);
    int ret = g_gm->addMemberToGroup(ANY_OS_ACCOUNT, 2, APP_ID, params);
    printf("MEMBER_JOIN_REQUEST result=%d\n", ret);
    return ret;
}

int main(int argc, char **argv)
{
    setbuf(stdout, NULL);
    if (argc < 2) {
        printf("usage: %s host | join <group-id> <host-ip> <host-port>\n", argv[0]);
        return 2;
    }
    if (InitPairing() != 0) {
        return 1;
    }

    if (strcmp(argv[1], "host") == 0) {
        if (LoadLocalGroup() != 0) {
            if (CreateLocalGroup() != 0) {
                return 1;
            }
            for (int i = 0; i < 30 && (!g_create_finished || g_group_id[0] == '\0'); i++) {
                sleep(1);
            }
        }
        printf("GROUP_ID=%s\n", g_group_id);
        g_join_finished = 0;
        /*
         * The peer's join request can only arrive after the operator has read
         * GROUP_ID off the serial console and driven the other node, so keep
         * the host available for five minutes instead of one.
         */
        for (int i = 0; i < 300 && !g_join_finished; i++) {
            sleep(1);
        }
        printf("PAIR_HOST_RESULT operation=%d result=%d\n", g_operation, g_result);
        return g_group_id[0] == '\0' ? 1 : 0;
    }

    if (strcmp(argv[1], "join") == 0 && argc == 5) {
        if (LoadLocalGroup() != 0) {
            g_finished = 0;
            if (CreateLocalGroup() != 0) {
                return 1;
            }
            for (int i = 0; i < 30 && !g_create_finished; i++) {
                sleep(1);
            }
        }
        g_join_finished = 0;
        (void)JoinGroup(argv[2], argv[3], argv[4]);
        for (int i = 0; i < 45 && !g_join_finished; i++) {
            sleep(1);
        }
        printf("PAIR_JOIN_RESULT operation=%d result=%d\n", g_operation, g_result);
        return g_result == 0 ? 0 : 1;
    }

    return 2;
}

/*
 * OH-CoBid Lite · OpenHarmony / openEuler Embedded 侧 DSoftBus 网关（C 版）
 * =====================================================================
 *
 * ## 为什么会有 C 版
 *
 * openEuler Embedded 的 DSoftBus **只提供 C API**（头文件在 `/usr/include/dsoftbus/`，
 * 链接 `libsoftbus_client.z`），**没有 ArkTS/ArkUI 运行时**——所以
 * `DSoftBusGateway.ets` 在 QEMU 那条路线上根本跑不起来。
 *
 * 但**桥接协议规格完全不变**（4 字节大端长度前缀 + 6 种 kind），
 * 因此 **Python 侧一行都不用改**。两个网关实现（ArkTS / C）共用同一套协议，
 * 由 `tests/test_dsoftbus_framing.py` 的 9 项一致性测试守着。
 *
 *     Python(本机) ──TCP──▶ 本网关 ──DSoftBus C API──▶ 对端网关 ──TCP──▶ Python(对端)
 *
 * ## 验证状态
 *
 * - 分帧与 JSON 字段提取：**逻辑与 Python/ArkTS 侧同规格**，有等价测试
 * - DSoftBus 调用：⚠️ **未编译、未在 QEMU 上运行**。API 名来自官方文档，
 *   签名细节见 `【待核对】` 标记，必须在 openEuler Embedded SDK 里对着头文件确认。
 *
 * ## 关键设计：网关不解析 message 内部
 *
 * 网关只提取三个**顶层标量字段**（`kind` / `to` / `node_id` / `message_id`），
 * `message` 对象则按**括号配对原样搬运**，绝不解析其内部结构。
 *
 * 这样做的理由很实际：C 里做完整 JSON 解析要么引入依赖（cJSON 等），
 * 要么写几百行易错的代码——而**网关根本不需要理解消息内容**，
 * 它只是搬运工。少解析一层，就少一类出错的可能。
 *
 * ## 编译
 *
 *     gcc dsoftbus_gateway.c -o dsoftbus_gateway \
 *         -I/usr/include/dsoftbus/ -L/usr/lib64 \
 *         -lsoftbus_client.z -lboundscheck -lpthread
 */

#include <arpa/inet.h>
#include <ctype.h>
#include <errno.h>
#include <netinet/in.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

/* 【待核对】以下三个头文件的路径与函数签名以 openEuler Embedded SDK 为准 */
#include "dsoftbus/discovery_service.h"
#include "dsoftbus/session.h"
#include "dsoftbus/softbus_bus_center.h"

#define BRIDGE_PORT 9527
#define MAX_FRAME_BYTES (1u << 20)
#define MAX_NODE_ID 64
#define MAX_CLIENTS 32

/* ============================================================ 分帧 */

/* 把 payload 编码为 [4 字节大端长度][UTF-8]。返回 write() 用的缓冲，调用方 free。 */
static uint8_t *frame_encode(const char *payload, size_t *out_len)
{
    size_t body = strlen(payload);
    if (body > MAX_FRAME_BYTES) {
        return NULL;
    }
    uint8_t *buf = malloc(4 + body);
    if (buf == NULL) {
        return NULL;
    }
    /* 手写大端：htonl 在小端机上正确转换，且不依赖平台 */
    uint32_t n = (uint32_t)body;
    buf[0] = (uint8_t)(n >> 24);
    buf[1] = (uint8_t)(n >> 16);
    buf[2] = (uint8_t)(n >> 8);
    buf[3] = (uint8_t)n;
    memcpy(buf + 4, payload, body);
    *out_len = 4 + body;
    return buf;
}

/* 与 ArkTS 的 FrameReader / Python 的 ArkTSFrameReader 等价的解析状态 */
typedef struct {
    uint8_t carry[MAX_FRAME_BYTES];
    size_t carry_len;
} frame_reader_t;

/*
 * 从 chunk 中切出所有完整帧，对每帧调用 on_frame。
 *
 * 返回值：0 正常；-1 表示帧长度非法（流已错位，调用方应断开连接）。
 */
static int frame_feed(frame_reader_t *r, const uint8_t *chunk, size_t len,
                      void (*on_frame)(const char *json, void *ctx), void *ctx)
{
    if (r->carry_len + len > MAX_FRAME_BYTES) {
        return -1; /* 残留过多：不可能是合法流 */
    }
    memcpy(r->carry + r->carry_len, chunk, len);
    r->carry_len += len;

    size_t offset = 0;
    while (r->carry_len - offset >= 4) {
        uint32_t length = ((uint32_t)r->carry[offset] << 24) |
                          ((uint32_t)r->carry[offset + 1] << 16) |
                          ((uint32_t)r->carry[offset + 2] << 8) |
                          (uint32_t)r->carry[offset + 3];
        if (length > MAX_FRAME_BYTES) {
            return -1;
        }
        if (r->carry_len - offset - 4 < length) {
            break; /* 半包：等后续数据 */
        }
        char *json = malloc(length + 1);
        if (json == NULL) {
            return -1;
        }
        memcpy(json, r->carry + offset + 4, length);
        json[length] = '\0';
        on_frame(json, ctx);
        free(json);
        offset += 4 + length;
    }
    memmove(r->carry, r->carry + offset, r->carry_len - offset);
    r->carry_len -= offset;
    return 0;
}

/* ============================================================ 极简 JSON 字段提取 */

/* 跳过空白 */
static const char *skip_ws(const char *p)
{
    while (*p && isspace((unsigned char)*p)) {
        p++;
    }
    return p;
}

/* 从 "key" 处跳到值的起始位置（跳过冒号）。找不到返回 NULL。 */
static const char *find_value(const char *json, const char *key)
{
    char pattern[64];
    snprintf(pattern, sizeof(pattern), "\"%s\"", key);
    const char *p = strstr(json, pattern);
    if (p == NULL) {
        return NULL;
    }
    p += strlen(pattern);
    p = skip_ws(p);
    if (*p != ':') {
        return NULL;
    }
    return skip_ws(p + 1);
}

/*
 * 取字符串字段的值（写入 out，转义序列按字面保留）。
 * 返回 0 成功，-1 失败。
 */
static int json_get_string(const char *json, const char *key, char *out, size_t cap)
{
    const char *p = find_value(json, key);
    if (p == NULL || *p != '"') {
        return -1;
    }
    p++;
    size_t n = 0;
    while (*p && *p != '"') {
        if (*p == '\\' && p[1] != '\0') {
            p++; /* 转义：原样搬运下一个字符 */
        }
        if (n + 1 < cap) {
            out[n++] = *p;
        }
        p++;
    }
    out[n] = '\0';
    return 0;
}

/*
 * 取一个**嵌套对象或数组**的原始子串，按括号配对扫描（字符串与转义感知）。
 * 调用方 free。
 *
 * 这是"网关不解析 message"的关键：我们只需要知道它在哪、到哪结束，
 * 不需要知道里面有什么。
 */
static char *json_get_raw_value(const char *json, const char *key)
{
    const char *p = find_value(json, key);
    if (p == NULL) {
        return NULL;
    }
    if (*p != '{' && *p != '[') {
        /* 标量：取到下一个逗号或右括号 */
        int depth_sentinel = 0;
        (void)depth_sentinel;
        const char *end = p;
        while (*end && *end != ',' && *end != '}' && *end != ']') {
            end++;
        }
        size_t n = (size_t)(end - p);
        char *out = malloc(n + 1);
        if (out == NULL) {
            return NULL;
        }
        memcpy(out, p, n);
        out[n] = '\0';
        return out;
    }

    char open = *p;
    char close = (open == '{') ? '}' : ']';
    int depth = 0;
    int in_string = 0;
    const char *end = p;
    while (*end) {
        char c = *end;
        if (in_string) {
            if (c == '\\' && end[1] != '\0') {
                end++;
            } else if (c == '"') {
                in_string = 0;
            }
        } else if (c == '"') {
            in_string = 1;
        } else if (c == open) {
            depth++;
        } else if (c == close) {
            depth--;
            if (depth == 0) {
                end++;
                break;
            }
        }
        end++;
    }
    if (depth != 0) {
        return NULL; /* 括号不配对：流已损坏 */
    }
    size_t n = (size_t)(end - p);
    char *out = malloc(n + 1);
    if (out == NULL) {
        return NULL;
    }
    memcpy(out, p, n);
    out[n] = '\0';
    return out;
}

/* ============================================================ 连接管理 */

typedef struct {
    int fd;
    char node_id[MAX_NODE_ID]; /* Python 侧 hello 时登记的 agent 名 */
    frame_reader_t reader;
    int in_use;
} client_t;

static client_t g_clients[MAX_CLIENTS];
static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;

static void send_frame(int fd, const char *payload)
{
    size_t len = 0;
    uint8_t *buf = frame_encode(payload, &len);
    if (buf == NULL) {
        return;
    }
    size_t sent = 0;
    while (sent < len) {
        ssize_t n = send(fd, buf + sent, len - sent, 0);
        if (n <= 0) {
            break;
        }
        sent += (size_t)n;
    }
    free(buf);
}

/* 取本机 python 连接对应的 fd；找不到返回 -1 */
static int find_client_fd(const char *node_id)
{
    int fd = -1;
    pthread_mutex_lock(&g_lock);
    for (int i = 0; i < MAX_CLIENTS; i++) {
        if (g_clients[i].in_use && strcmp(g_clients[i].node_id, node_id) == 0) {
            fd = g_clients[i].fd;
            break;
        }
    }
    pthread_mutex_unlock(&g_lock);
    return fd;
}

/* ============================================================ DSoftBus 适配 */

/* 【待核对】会话 id 的类型（int32_t?）与 CreateSessionServer 的完整签名以 SDK 为准 */
static int g_session_id = -1;
static char g_local_device_id[128] = {0};

/*
 * agent 节点名 → 它所在的设备 id。
 *
 * 为什么需要这张表：Python 侧说的是"发给 agent_B"，而软总线说的是"发给某台设备"。
 * 这一步映射必须由网关维护——它才知道哪个 agent 挂在哪台设备上。
 * 双节点场景只有一条会话，建立时登记即可。
 */
#define MAX_AGENT_ROUTES 16
static struct {
    char agent[MAX_NODE_ID];
    char device[128];
} g_routes[MAX_AGENT_ROUTES];
static int g_route_count = 0;

static void route_add(const char *agent, const char *device)
{
    pthread_mutex_lock(&g_lock);
    for (int i = 0; i < g_route_count; i++) {
        if (strcmp(g_routes[i].agent, agent) == 0) {
            strncpy(g_routes[i].device, device, sizeof(g_routes[i].device) - 1);
            pthread_mutex_unlock(&g_lock);
            return;
        }
    }
    if (g_route_count < MAX_AGENT_ROUTES) {
        strncpy(g_routes[g_route_count].agent, agent, MAX_NODE_ID - 1);
        strncpy(g_routes[g_route_count].device, device, sizeof(g_routes[0].device) - 1);
        g_route_count++;
    }
    pthread_mutex_unlock(&g_lock);
}

static const char *find_device_of_agent(const char *agent)
{
    const char *found = NULL;
    pthread_mutex_lock(&g_lock);
    for (int i = 0; i < g_route_count; i++) {
        if (strcmp(g_routes[i].agent, agent) == 0) {
            found = g_routes[i].device;
            break;
        }
    }
    pthread_mutex_unlock(&g_lock);
    return found;
}

static void deliver_to_python(const char *json); /* 前向声明 */

/* 对端设备方向的残留缓冲（双节点一份足够；多设备需按 deviceId 分桶） */
static frame_reader_t g_dev_reader;

static void on_dev_frame(const char *json, void *ctx)
{
    (void)ctx;
    deliver_to_python(json);
}

/*
 * 收到对端设备经软总线发来的数据 → 解帧 → 投给本机对应的 Python 连接。
 *
 * 【待核对】回调签名（参数个数与类型）以 session.h 为准。若该版本回调里带
 * 对端 deviceId，应当据此为每台设备各留一份 reader，而不是共用 g_dev_reader。
 */
static void on_bytes_received(int session_id, const unsigned char *data, uint32_t len)
{
    (void)session_id;
    if (frame_feed(&g_dev_reader, data, (size_t)len, on_dev_frame, NULL) != 0) {
        fprintf(stderr, "[gateway] 设备方向分帧失败（流已错位）\n");
    }
}

/* 处理来自设备的一帧：{"kind":"recv","message":{...}} */
static void deliver_to_python(const char *json)
{
    char kind[32] = {0};
    if (json_get_string(json, "kind", kind, sizeof(kind)) != 0) {
        return;
    }
    if (strcmp(kind, "recv") != 0) {
        return;
    }
    char *msg = json_get_raw_value(json, "message");
    if (msg == NULL) {
        return;
    }
    /* 从 message 里取 receiver —— 只取这一个标量字段用于路由 */
    char receiver[MAX_NODE_ID] = {0};
    if (json_get_string(msg, "receiver", receiver, sizeof(receiver)) != 0) {
        free(msg);
        return;
    }
    int fd = find_client_fd(receiver);
    if (fd >= 0) {
        char *out = malloc(strlen(msg) + 128);
        if (out != NULL) {
            snprintf(out, strlen(msg) + 128, "{\"kind\":\"recv\",\"message\":%s}", msg);
            send_frame(fd, out);
            free(out);
        }
    }
    free(msg);
}

/* ============================================================ 帧处理 */

static void handle_hello(const char *json, int fd, int slot)
{
    char node_id[MAX_NODE_ID] = {0};
    if (json_get_string(json, "node_id", node_id, sizeof(node_id)) != 0) {
        return;
    }
    pthread_mutex_lock(&g_lock);
    strncpy(g_clients[slot].node_id, node_id, MAX_NODE_ID - 1);
    pthread_mutex_unlock(&g_lock);
    printf("[gateway] python node registered: %s\n", node_id);
}

static void handle_discover(int fd)
{
    /* 【待核对】GetAllNodeDeviceInfo 的完整签名与 NodeBasicInfo 字段以 SDK 为准 */
    int32_t info_num = 16;
    NodeBasicInfo **infos = malloc(sizeof(NodeBasicInfo *) * (size_t)info_num);
    if (infos == NULL) {
        send_frame(fd, "{\"kind\":\"devices\",\"devices\":[]}");
        return;
    }
    int ret = GetAllNodeDeviceInfo("ohcobid", infos, &info_num);
    if (ret != 0 || info_num <= 0) {
        free(infos);
        send_frame(fd, "{\"kind\":\"devices\",\"devices\":[]}");
        return;
    }

    char *buf = malloc(256 * (size_t)info_num + 64);
    if (buf == NULL) {
        free(infos);
        return;
    }
    size_t used = (size_t)snprintf(buf, 64, "{\"kind\":\"devices\",\"devices\":[");
    for (int32_t i = 0; i < info_num; i++) {
        /*
         * trusted 的含义与 Python/ArkTS 侧一致：**被发现 ≠ 已信任**。
         * 这里保守地报 false，真正置 true 要在绑定流程成功后。
         */
        used += (size_t)snprintf(buf + used, 220,
                                 "%s{\"device_id\":\"%s\",\"device_name\":\"%s\","
                                 "\"device_type\":%d,\"network_id\":\"%s\",\"trusted\":false}",
                                 (i == 0) ? "" : ",", infos[i]->networkId,
                                 infos[i]->deviceName, infos[i]->deviceTypeId,
                                 infos[i]->networkId);
    }
    snprintf(buf + used, 8, "]}");
    send_frame(fd, buf);

    for (int32_t i = 0; i < info_num; i++) {
        FreeNodeInfo(infos[i]);
    }
    free(infos);
    free(buf);
}

/* 把 message 经 DSoftBus 发给目标设备上的 agent。返回 1 成功、0 失败。 */
static int forward_via_dsoftbus(const char *target_agent, const char *message_json)
{
    char *target_device = find_device_of_agent(target_agent); /* 【待核对】需自建映射 */
    if (target_device == NULL) {
        return 0;
    }
    if (g_session_id < 0) {
        return 0; /* 会话未建立：如实返回失败，让 Python 侧记进 broadcast_drops */
    }

    char payload[8192];
    snprintf(payload, sizeof(payload), "{\"kind\":\"recv\",\"message\":%s}", message_json);

    /* 【待核对】SendBytes 的完整签名（sessionId, data, len）以 session.h 为准 */
    int ret = SendBytes(g_session_id, (const unsigned char *)payload,
                        (unsigned int)strlen(payload));
    return (ret == 0) ? 1 : 0;
}

static void handle_send(const char *json, int fd)
{
    char target[MAX_NODE_ID] = {0};
    char message_id[64] = {0};
    json_get_string(json, "to", target, sizeof(target));
    char *msg = json_get_raw_value(json, "message");
    if (msg == NULL) {
        return;
    }
    /* message_id 在 message 内部 */
    json_get_string(msg, "message_id", message_id, sizeof(message_id));

    /*
     * ⚠️ ok 必须如实回传。Python 侧靠它统计 broadcast_drops；
     * 永远回 true 会让链路劣化在实验指标里完全不可见。
     */
    int ok = forward_via_dsoftbus(target, msg);
    char reply[256];
    snprintf(reply, sizeof(reply),
             "{\"kind\":\"send_ok\",\"message_id\":\"%s\",\"ok\":%s}",
             message_id, ok ? "true" : "false");
    send_frame(fd, reply);
    free(msg);
}

static void on_frame(const char *json, void *ctx)
{
    int slot = (int)(intptr_t)ctx;
    int fd = g_clients[slot].fd;

    char kind[32] = {0};
    if (json_get_string(json, "kind", kind, sizeof(kind)) != 0) {
        return;
    }
    if (strcmp(kind, "hello") == 0) {
        handle_hello(json, fd, slot);
    } else if (strcmp(kind, "discover") == 0) {
        handle_discover(fd);
    } else if (strcmp(kind, "send") == 0) {
        handle_send(json, fd);
    }
}

static void *client_thread(void *arg)
{
    int slot = (int)(intptr_t)arg;
    int fd = g_clients[slot].fd;
    uint8_t buf[4096];

    for (;;) {
        ssize_t n = recv(fd, buf, sizeof(buf), 0);
        if (n <= 0) {
            break;
        }
        if (frame_feed(&g_clients[slot].reader, buf, (size_t)n, on_frame,
                       (void *)(intptr_t)slot) != 0) {
            fprintf(stderr, "[gateway] 分帧失败，断开连接\n");
            break;
        }
    }

    pthread_mutex_lock(&g_lock);
    g_clients[slot].in_use = 0;
    g_clients[slot].reader.carry_len = 0;
    g_clients[slot].node_id[0] = '\0';
    pthread_mutex_unlock(&g_lock);
    close(fd);
    return NULL;
}

int main(void)
{
    printf("[gateway] OH-CoBid Lite DSoftBus gateway (C) 端口 %d\n", BRIDGE_PORT);

    int server_fd = socket(AF_INET, SOCK_STREAM, 0);
    if (server_fd < 0) {
        perror("socket");
        return 1;
    }
    int opt = 1;
    setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));

    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK); /* 只监听回环：Python 就在本机 */
    addr.sin_port = htons(BRIDGE_PORT);
    if (bind(server_fd, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        perror("bind");
        close(server_fd);
        return 1;
    }
    if (listen(server_fd, MAX_CLIENTS) < 0) {
        perror("listen");
        close(server_fd);
        return 1;
    }
    printf("[gateway] 已监听 127.0.0.1:%d，等待 Python 侧连接\n", BRIDGE_PORT);

    for (;;) {
        int fd = accept(server_fd, NULL, NULL);
        if (fd < 0) {
            continue;
        }
        int slot = -1;
        for (int i = 0; i < MAX_CLIENTS; i++) {
            if (!g_clients[i].in_use) {
                slot = i;
                break;
            }
        }
        if (slot < 0) {
            fprintf(stderr, "[gateway] 连接数已满，拒绝\n");
            close(fd);
            continue;
        }
        g_clients[slot].in_use = 1;
        g_clients[slot].fd = fd;
        g_clients[slot].reader.carry_len = 0;

        pthread_t th;
        pthread_create(&th, NULL, client_thread, (void *)(intptr_t)slot);
        pthread_detach(th);
    }
    return 0;
}

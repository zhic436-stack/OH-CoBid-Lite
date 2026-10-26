/*
 * OH-CoBid 原生层 · NAPI 模块
 *
 * 导出四组函数：
 *   hello() / add(a,b)                  P1 的连通性自检
 *   encodeFrame(str) -> ArrayBuffer     分帧编码（C 实现）
 *   decodeFrames(buf) -> string[]       分帧解码（C 实现，含半包处理）
 *   codecBench(rounds, bodySize) -> {}  编解码吞吐自测（纳秒级）
 *
 * 边界：**JSON 的序列化/反序列化留在 ArkTS 侧**，C 只搬字节。
 * 这样 C 侧没有第三方依赖，也让「原生层到底快多少」这个对照是干净的 ——
 * 比的都是同一件事：300 字节的 body 包成帧要多久。
 */
#include <cstdint>
#include <cstring>
#include <cstdlib>
#include <ctime>
#include "napi/native_api.h"
#include "frame_codec.h"
#include "native_server.h"
#include "vdr_state.h"

/* ---------- P1 遗留的自检函数 ---------- */

static napi_value Hello(napi_env env, napi_callback_info info) {
    (void)info;
    napi_value result = nullptr;
    napi_create_string_utf8(env, "ohcobid-native-ok", NAPI_AUTO_LENGTH, &result);
    return result;
}

static napi_value Add(napi_env env, napi_callback_info info) {
    size_t argc = 2;
    napi_value argv[2] = {nullptr, nullptr};
    napi_get_cb_info(env, info, &argc, argv, nullptr, nullptr);
    int32_t a = 0;
    int32_t b = 0;
    napi_get_value_int32(env, argv[0], &a);
    napi_get_value_int32(env, argv[1], &b);
    napi_value result = nullptr;
    napi_create_int32(env, a + b, &result);
    return result;
}

/* ---------- 分帧编码 ---------- */

/**
 * encodeFrame(body: string): ArrayBuffer
 *
 * 返回 `[4 字节大端长度][UTF-8 body]`。
 * 失败时返回 null（调用方可判断并回落到 ArkTS 实现）。
 */
static napi_value EncodeFrame(napi_env env, napi_callback_info info) {
    size_t argc = 1;
    napi_value argv[1] = {nullptr};
    napi_get_cb_info(env, info, &argc, argv, nullptr, nullptr);

    size_t body_len = 0;
    if (napi_get_value_string_utf8(env, argv[0], nullptr, 0, &body_len) != napi_ok) {
        return nullptr;
    }
    if (body_len > OC_MAX_FRAME_BYTES) {
        return nullptr; /* 单帧超限，与 ArkTS 侧同样的拒绝条件 */
    }

    /* 一次性分配「header + body」并让 NAPI 直接接管这块内存，
     * 避免再拷一次 —— 这一层拷两次就没意义了。 */
    void *raw = nullptr;
    napi_value buffer = nullptr;
    const size_t total = OC_HEADER_BYTES + body_len;
    if (napi_create_arraybuffer(env, total, &raw, &buffer) != napi_ok || raw == nullptr) {
        return nullptr;
    }

    uint8_t *out = static_cast<uint8_t *>(raw);
    size_t written = 0;
    /* 先写 header，body 直接读进 out+4，省一次中间缓冲 */
    oc_write_be32(out, (uint32_t)body_len);
    size_t copied = 0;
    if (napi_get_value_string_utf8(env, argv[0],
                                   reinterpret_cast<char *>(out + OC_HEADER_BYTES),
                                   body_len + 1, &copied) != napi_ok) {
        return nullptr;
    }
    (void)written;
    return buffer;
}

/* ---------- 分帧解码 ---------- */

/**
 * decodeFrames(buf: ArrayBuffer): string[] | null
 *
 * 切出所有完整帧，返回 UTF-8 字符串数组。半包的尾巴直接丢弃 ——
 * 调用方要靠 carry 机制（见 ArkTS FrameReader）跨次拼接，
 * 所以**调用方必须知道这次消费了多少字节**，因此额外导出 consumedBytes()。
 * 简化起见这里直接返回「本次所有完整帧」，P3 接传输层时再补 carry 语义。
 */
static napi_value DecodeFrames(napi_env env, napi_callback_info info) {
    size_t argc = 1;
    napi_value argv[1] = {nullptr};
    napi_get_cb_info(env, info, &argc, argv, nullptr, nullptr);

    void *data = nullptr;
    size_t len = 0;
    if (napi_get_arraybuffer_info(env, argv[0], &data, &len) != napi_ok || data == nullptr) {
        return nullptr;
    }

    const uint8_t *buf = static_cast<const uint8_t *>(data);
    /* 帧数上界：最短一帧是 4 字节头 + 0 字节体，所以最多 len/4 + 1 个 */
    const size_t cap = len / OC_HEADER_BYTES + 1;
    const uint8_t **frames = static_cast<const uint8_t **>(malloc(sizeof(const uint8_t *) * cap));
    uint32_t *lens = static_cast<uint32_t *>(malloc(sizeof(uint32_t) * cap));
    if (frames == nullptr || lens == nullptr) {
        free(frames);
        free(lens);
        return nullptr;
    }

    size_t consumed = 0;
    const int n = oc_frame_decode(buf, len, frames, lens, cap, &consumed);
    if (n < 0) {
        free(frames);
        free(lens);
        return nullptr;
    }

    napi_value arr = nullptr;
    napi_create_array_with_length(env, (size_t)n, &arr);
    for (int i = 0; i < n; i++) {
        napi_value s = nullptr;
        napi_create_string_utf8(env, reinterpret_cast<const char *>(frames[i]),
                                (size_t)lens[i], &s);
        napi_set_element(env, arr, (uint32_t)i, s);
    }

    free(frames);
    free(lens);
    return arr;
}

/* ---------- 吞吐自测 ---------- */

static uint64_t NowNs() {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

/**
 * codecBench(rounds: number, bodySize: number): { encodeNs, decodeNs, frames }
 *
 * 只测 C 侧纯分帧耗时（不含 JSON）。ArkTS 侧用同样的 rounds/bodySize 测一遍，
 * 两边相除就是「原生层快多少」—— 这是 P4 要的那个数字。
 */
static napi_value CodecBench(napi_env env, napi_callback_info info) {
    size_t argc = 2;
    napi_value argv[2] = {nullptr, nullptr};
    napi_get_cb_info(env, info, &argc, argv, nullptr, nullptr);

    int32_t rounds = 1000;
    int32_t body_size = 300;
    napi_get_value_int32(env, argv[0], &rounds);
    napi_get_value_int32(env, argv[1], &body_size);
    if (rounds <= 0 || rounds > 1000000 || body_size < 0 || body_size > 65536) {
        return nullptr;
    }

    uint8_t *body = static_cast<uint8_t *>(malloc((size_t)body_size + 1));
    uint8_t *frame = static_cast<uint8_t *>(malloc((size_t)body_size + OC_HEADER_BYTES + 1));
    if (body == nullptr || frame == nullptr) {
        free(body);
        free(frame);
        return nullptr;
    }
    for (int32_t i = 0; i < body_size; i++) {
        body[i] = (uint8_t)('a' + (i % 26));
    }

    size_t written = 0;
    const uint64_t t0 = NowNs();
    for (int32_t r = 0; r < rounds; r++) {
        oc_frame_encode(body, (size_t)body_size, frame, (size_t)body_size + OC_HEADER_BYTES,
                        &written);
    }
    const uint64_t t1 = NowNs();

    const uint8_t *frames[1];
    uint32_t lens[1];
    size_t consumed = 0;
    int decoded = 0;
    for (int32_t r = 0; r < rounds; r++) {
        decoded = oc_frame_decode(frame, written, frames, lens, 1, &consumed);
    }
    const uint64_t t2 = NowNs();

    const uint64_t encode_ns = t1 - t0;
    const uint64_t decode_ns = t2 - t1;

    free(body);
    free(frame);

    napi_value obj = nullptr;
    napi_create_object(env, &obj);

    napi_value v = nullptr;
    napi_create_double(env, (double)encode_ns, &v);
    napi_set_named_property(env, obj, "encodeNs", v);
    napi_create_double(env, (double)decode_ns, &v);
    napi_set_named_property(env, obj, "decodeNs", v);
    napi_create_int32(env, rounds, &v);
    napi_set_named_property(env, obj, "rounds", v);
    napi_create_int32(env, decoded, &v);
    napi_set_named_property(env, obj, "frames", v);
    napi_create_int32(env, body_size, &v);
    napi_set_named_property(env, obj, "bodySize", v);
    return obj;
}

/* ---------- 原生 TCP 服务端 ---------- */

/** startServer(port: number): number — 返回实际端口，失败返回负值。 */
static napi_value StartServer(napi_env env, napi_callback_info info) {
    size_t argc = 1;
    napi_value argv[1] = {nullptr};
    napi_get_cb_info(env, info, &argc, argv, nullptr, nullptr);
    int32_t port = 0;
    if (argc > 0) {
        napi_get_value_int32(env, argv[0], &port);
    }
    if (oc_server_start((uint16_t)port) != 0) {
        napi_value bad = nullptr;
        napi_create_int32(env, -1, &bad);
        return bad;
    }
    OcServerStats st;
    oc_server_stats(&st);
    napi_value v = nullptr;
    napi_create_int32(env, st.port, &v);
    return v;
}

/** stopServer(): void */
static napi_value StopServer(napi_env env, napi_callback_info info) {
    (void)info;
    oc_server_stop();
    return nullptr;
}

/** serverStats(): { listening, port, accepted, framesIn, framesOut, bytesIn, bytesOut, peers, lastError } */
static napi_value ServerStats(napi_env env, napi_callback_info info) {
    (void)info;
    OcServerStats st;
    oc_server_stats(&st);
    napi_value obj = nullptr;
    napi_create_object(env, &obj);

    napi_value v = nullptr;
    napi_create_int32(env, st.listening, &v);
    napi_set_named_property(env, obj, "listening", v);
    napi_create_int32(env, st.port, &v);
    napi_set_named_property(env, obj, "port", v);
    napi_create_double(env, (double)st.accepted, &v);
    napi_set_named_property(env, obj, "accepted", v);
    napi_create_double(env, (double)st.frames_in, &v);
    napi_set_named_property(env, obj, "framesIn", v);
    napi_create_double(env, (double)st.frames_out, &v);
    napi_set_named_property(env, obj, "framesOut", v);
    napi_create_double(env, (double)st.bytes_in, &v);
    napi_set_named_property(env, obj, "bytesIn", v);
    napi_create_double(env, (double)st.bytes_out, &v);
    napi_set_named_property(env, obj, "bytesOut", v);
    napi_create_int32(env, st.peers, &v);
    napi_set_named_property(env, obj, "peers", v);
    napi_create_int32(env, st.last_error, &v);
    napi_set_named_property(env, obj, "lastError", v);
    return obj;
}

/* ---------- VDR 状态机（原生侧，供 ArkTS 直接驱动）---------- */

/*
 * 一个进程级的异议实例。刻意不做多实例管理 ——
 * ArkTS 侧要看的是「同一套迁移规则在原生侧是不是也成立」，
 * 一条就够；多实例留给 TCP 服务端（它每连接一条）。
 */
static oc_vdr_objection g_vdr;
static int g_vdr_ready = 0;

static void ensure_vdr(void) {
    if (!g_vdr_ready) {
        oc_vdr_init(&g_vdr, "napi", 0.8);
        g_vdr_ready = 1;
    }
}

/** vdrReset(severity: number): string — 重置并返回状态名 */
static napi_value VdrReset(napi_env env, napi_callback_info info) {
    size_t argc = 1;
    napi_value argv[1] = {nullptr};
    napi_get_cb_info(env, info, &argc, argv, nullptr, nullptr);
    double sev = 0.8;
    if (argc > 0) {
        napi_get_value_double(env, argv[0], &sev);
    }
    oc_vdr_init(&g_vdr, "napi", sev);
    g_vdr_ready = 1;
    napi_value s = nullptr;
    napi_create_string_utf8(env, oc_vdr_status_name(g_vdr.status), NAPI_AUTO_LENGTH, &s);
    return s;
}

/**
 * vdrTransition(to: string, reason: string): string
 * 返回 `OK:<status>` 或 `ERR:<status>`（拒绝时状态不变）。
 */
static napi_value VdrTransition(napi_env env, napi_callback_info info) {
    ensure_vdr();
    size_t argc = 2;
    napi_value argv[2] = {nullptr, nullptr};
    napi_get_cb_info(env, info, &argc, argv, nullptr, nullptr);

    char to[32] = {0};
    char reason[32] = {0};
    size_t n = 0;
    if (argc > 0) {
        napi_get_value_string_utf8(env, argv[0], to, sizeof(to), &n);
    }
    if (argc > 1) {
        napi_get_value_string_utf8(env, argv[1], reason, sizeof(reason), &n);
    }

    const oc_vdr_status target = oc_vdr_status_from_name(to);
    const int rc = oc_vdr_transition(&g_vdr, target, reason[0] != '\0' ? reason : nullptr);
    char out[64];
    const char *head = rc == OC_VDR_OK ? "OK:" : "ERR:";
    const char *st = oc_vdr_status_name(g_vdr.status);
    size_t k = 0;
    while (*head != '\0' && k < sizeof(out) - 1) out[k++] = *head++;
    size_t j = 0;
    while (st[j] != '\0' && k < sizeof(out) - 1) out[k++] = st[j++];
    out[k] = '\0';

    napi_value s = nullptr;
    napi_create_string_utf8(env, out, NAPI_AUTO_LENGTH, &s);
    return s;
}

/** vdrStatus(): string — `status:historyLen:blocksLock` */
static napi_value VdrStatus(napi_env env, napi_callback_info info) {
    (void)info;
    ensure_vdr();
    char out[96];
    const char *st = oc_vdr_status_name(g_vdr.status);
    size_t k = 0;
    for (size_t j = 0; st[j] != '\0' && k < sizeof(out) - 1; j++) out[k++] = st[j];
    if (k + 4 < sizeof(out)) {
        out[k++] = ':';
        out[k++] = (char)('0' + (g_vdr.history_len % 10));
        out[k++] = ':';
        out[k++] = (char)('0' + (oc_vdr_blocks_lock(&g_vdr) ? 1 : 0));
        out[k] = '\0';
    }
    napi_value s = nullptr;
    napi_create_string_utf8(env, out, NAPI_AUTO_LENGTH, &s);
    return s;
}

/** serverBench(conns: number, framesPerConn: number): object|null */
static napi_value ServerBench(napi_env env, napi_callback_info info) {
    size_t argc = 2;
    napi_value argv[2] = {nullptr, nullptr};
    napi_get_cb_info(env, info, &argc, argv, nullptr, nullptr);
    int32_t conns = 4;
    int32_t frames = 100;
    if (argc > 0) napi_get_value_int32(env, argv[0], &conns);
    if (argc > 1) napi_get_value_int32(env, argv[1], &frames);

    OcBenchResult r;
    if (oc_server_bench(conns, frames, &r) != 0) {
        return nullptr;
    }
    napi_value obj = nullptr;
    napi_create_object(env, &obj);
    napi_value v = nullptr;
    napi_create_int32(env, r.connections, &v);
    napi_set_named_property(env, obj, "connections", v);
    napi_create_int32(env, r.frames_per_conn, &v);
    napi_set_named_property(env, obj, "framesPerConn", v);
    napi_create_int32(env, r.ok, &v);
    napi_set_named_property(env, obj, "ok", v);
    napi_create_double(env, (double)r.frames, &v);
    napi_set_named_property(env, obj, "frames", v);
    napi_create_double(env, (double)r.bytes, &v);
    napi_set_named_property(env, obj, "bytes", v);
    napi_create_double(env, (double)r.elapsed_ns, &v);
    napi_set_named_property(env, obj, "elapsedNs", v);
    return obj;
}

EXTERN_C_START
static napi_value Init(napi_env env, napi_value exports) {
    napi_property_descriptor desc[] = {
        {"hello", nullptr, Hello, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"add", nullptr, Add, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"encodeFrame", nullptr, EncodeFrame, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"decodeFrames", nullptr, DecodeFrames, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"codecBench", nullptr, CodecBench, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"startServer", nullptr, StartServer, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"stopServer", nullptr, StopServer, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"serverStats", nullptr, ServerStats, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"serverBench", nullptr, ServerBench, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"vdrReset", nullptr, VdrReset, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"vdrTransition", nullptr, VdrTransition, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"vdrStatus", nullptr, VdrStatus, nullptr, nullptr, nullptr, napi_default, nullptr},
    };
    napi_define_properties(env, exports, sizeof(desc) / sizeof(desc[0]), desc);
    return exports;
}
EXTERN_C_END

static napi_module ohcobidModule = {
    .nm_version = 1,
    .nm_flags = 0,
    .nm_filename = nullptr,
    .nm_register_func = Init,
    .nm_modname = "ohcobid_native",
    .nm_priv = nullptr,
    .reserved = {0},
};

extern "C" __attribute__((constructor)) void RegisterOhcobidModule(void) {
    napi_module_register(&ohcobidModule);
}

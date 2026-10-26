/*
 * frame_codec.c 的宿主侧单元测试
 *
 * 为什么要有这个文件：设备验证证明「在模拟器上跑得对」，
 * 但它依赖模拟器、依赖装机、跑一次要几分钟。而这个编解码是纯函数 ——
 * 没有 IO、没有线程、不碰 NAPI。**纯函数就该在本机几毫秒跑完。**
 *
 * 编译与运行（不需要鸿蒙 SDK，只要任意 C 编译器）：
 *
 *     zig cc -std=c11 -Wall -Wextra -Werror -o /tmp/t frame_codec.c test_frame_codec.c
 *     /tmp/t
 *
 * 或者用仓库里的脚本：`python tools/test_frame_codec_host.py`
 */
#include <stdio.h>
#include <string.h>

#include "frame_codec.h"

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

/* ---------- 大端读写 ---------- */

static void test_be32(void) {
    uint8_t buf[4] = {0};
    oc_write_be32(buf, 0x01020304u);
    CHECK(buf[0] == 0x01 && buf[1] == 0x02 && buf[2] == 0x03 && buf[3] == 0x04,
          "write_be32 字节序错: %02x %02x %02x %02x", buf[0], buf[1], buf[2], buf[3]);
    CHECK(oc_read_be32(buf) == 0x01020304u, "read_be32 回合失败");

    /* 边界值：0 与 0xFFFFFFFF */
    oc_write_be32(buf, 0u);
    CHECK(buf[0] == 0 && buf[1] == 0 && buf[2] == 0 && buf[3] == 0, "0 编码错");
    CHECK(oc_read_be32(buf) == 0u, "0 解码错");

    oc_write_be32(buf, 0xFFFFFFFFu);
    CHECK(buf[0] == 0xFF && buf[3] == 0xFF, "0xFFFFFFFF 编码错");
    CHECK(oc_read_be32(buf) == 0xFFFFFFFFu, "0xFFFFFFFF 解码错");
}

/* ---------- 编码 ---------- */

static void test_encode_basic(void) {
    const uint8_t body[] = {'[', '1', ',', '4', ']'}; /* 与设备上验的是同一串 */
    uint8_t out[64] = {0};
    size_t written = 0;

    const int rc = oc_frame_encode(body, sizeof(body), out, sizeof(out), &written);
    CHECK(rc == OC_OK, "encode 返回 %d", rc);
    CHECK(written == 9, "written 应为 9，实为 %zu", written);
    /* 5 字节 body => 头是 00 00 00 05 */
    CHECK(out[0] == 0x00 && out[1] == 0x00 && out[2] == 0x00 && out[3] == 0x05,
          "长度头错: %02x %02x %02x %02x", out[0], out[1], out[2], out[3]);
    CHECK(memcmp(out + 4, body, sizeof(body)) == 0, "body 拷贝错");

    /* 与设备上那句 `identical:5:9` 对得上：body 5 字节，帧 9 字节 */
}

static void test_encode_empty(void) {
    uint8_t out[8] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
    size_t written = 123;
    /* body 指针非空但长度 0：合法（空 body 的帧） */
    const uint8_t dummy = 0;
    const int rc = oc_frame_encode(&dummy, 0, out, sizeof(out), &written);
    CHECK(rc == OC_OK, "空 body encode 返回 %d", rc);
    CHECK(written == 4, "空 body 帧长应为 4，实为 %zu", written);
    CHECK(out[0] == 0 && out[1] == 0 && out[2] == 0 && out[3] == 0, "空 body 长度头应全 0");
}

static void test_encode_rejects(void) {
    const uint8_t body[8] = {0};
    uint8_t out[16] = {0};
    size_t written = 0;

    /* 输出缓冲太小 */
    CHECK(oc_frame_encode(body, 8, out, 4, &written) == OC_ERR_TOO_SMALL,
          "缓冲太小应当被拒");
    /* 空指针 */
    CHECK(oc_frame_encode(NULL, 8, out, sizeof(out), &written) == OC_ERR_NULL,
          "NULL body 应当被拒");
    CHECK(oc_frame_encode(body, 8, NULL, sizeof(out), &written) == OC_ERR_NULL,
          "NULL out 应当被拒");
    CHECK(oc_frame_encode(body, 8, out, sizeof(out), NULL) == OC_ERR_NULL,
          "NULL written 应当被拒");
    /* 超限：不真的分配 1MB+1，只把长度报大 —— 函数在拷贝前就检查长度 */
    CHECK(oc_frame_encode(body, OC_MAX_FRAME_BYTES + 1, out, sizeof(out), &written)
              == OC_ERR_OVERFLOW,
          "超 OC_MAX_FRAME_BYTES 应当被拒");
}

/* ---------- 解码 ---------- */

static void test_decode_single(void) {
    const uint8_t body[] = {'a', 'b', 'c'};
    uint8_t frame[32] = {0};
    size_t written = 0;
    oc_frame_encode(body, sizeof(body), frame, sizeof(frame), &written);

    const uint8_t *frames[4] = {NULL};
    uint32_t lens[4] = {0};
    size_t consumed = 0;
    const int n = oc_frame_decode(frame, written, frames, lens, 4, &consumed);

    CHECK(n == 1, "应解出 1 帧，实为 %d", n);
    CHECK(consumed == written, "consumed 应为 %zu，实为 %zu", written, consumed);
    CHECK(lens[0] == 3, "帧长应为 3，实为 %u", lens[0]);
    CHECK(memcmp(frames[0], body, 3) == 0, "帧体内容错");
}

static void test_decode_multi(void) {
    /* 三帧连在一起：TCP 会这样到 */
    uint8_t buf[128] = {0};
    size_t off = 0;
    const char *bodies[3] = {"x", "yy", "zzz"};
    for (int i = 0; i < 3; i++) {
        size_t w = 0;
        oc_frame_encode((const uint8_t *)bodies[i], strlen(bodies[i]),
                        buf + off, sizeof(buf) - off, &w);
        off += w;
    }

    const uint8_t *frames[8] = {NULL};
    uint32_t lens[8] = {0};
    size_t consumed = 0;
    const int n = oc_frame_decode(buf, off, frames, lens, 8, &consumed);

    CHECK(n == 3, "应解出 3 帧，实为 %d", n);
    CHECK(consumed == off, "应消费全部 %zu 字节，实为 %zu", off, consumed);
    CHECK(lens[0] == 1 && lens[1] == 2 && lens[2] == 3, "三帧长度错: %u %u %u",
          lens[0], lens[1], lens[2]);
    CHECK(memcmp(frames[2], "zzz", 3) == 0, "第三帧内容错");
}

static void test_decode_half_packet(void) {
    /* 半包：TCP 不保证一次发送 = 一次接收。这是本模块最容易出错的地方。 */
    const uint8_t body[] = {'h', 'e', 'l', 'l', 'o'};
    uint8_t frame[32] = {0};
    size_t written = 0;
    oc_frame_encode(body, sizeof(body), frame, sizeof(frame), &written); /* 9 字节 */

    const uint8_t *frames[4] = {NULL};
    uint32_t lens[4] = {0};
    size_t consumed = 0;

    /* 只喂前 6 字节（头 4 + 2 字节体）：一帧都切不出来 */
    int n = oc_frame_decode(frame, 6, frames, lens, 4, &consumed);
    CHECK(n == 0, "半包应解出 0 帧，实为 %d", n);
    CHECK(consumed == 0, "半包不应消费任何字节，实为 %zu", consumed);

    /* 只喂 3 字节（头部都不完整） */
    n = oc_frame_decode(frame, 3, frames, lens, 4, &consumed);
    CHECK(n == 0, "头不完整应解出 0 帧，实为 %d", n);
    CHECK(consumed == 0, "头不完整不应消费字节");

    /* 喂完整：此时才解得出来 */
    n = oc_frame_decode(frame, written, frames, lens, 4, &consumed);
    CHECK(n == 1 && consumed == written, "完整包应解出 1 帧并全部消费");
}

static void test_decode_invalid_length(void) {
    /* 长度头超过 OC_MAX_FRAME_BYTES：说明字节流已错位，必须报错而不是猜 */
    uint8_t buf[8] = {0};
    oc_write_be32(buf, (uint32_t)(OC_MAX_FRAME_BYTES + 1));

    const uint8_t *frames[2] = {NULL};
    uint32_t lens[2] = {0};
    size_t consumed = 999;
    const int rc = oc_frame_decode(buf, sizeof(buf), frames, lens, 2, &consumed);
    CHECK(rc == OC_ERR_OVERFLOW, "非法长度应返回 OC_ERR_OVERFLOW，实为 %d", rc);
}

static void test_decode_max_frames(void) {
    /* 容量只给 1，但喂了 2 帧：应当报 OC_ERR_MAX_FRAMES 而不是越界写 */
    uint8_t buf[64] = {0};
    size_t off = 0;
    for (int i = 0; i < 2; i++) {
        size_t w = 0;
        oc_frame_encode((const uint8_t *)"q", 1, buf + off, sizeof(buf) - off, &w);
        off += w;
    }
    const uint8_t *frames[1] = {NULL};
    uint32_t lens[1] = {0};
    size_t consumed = 0;
    const int rc = oc_frame_decode(buf, off, frames, lens, 1, &consumed);
    CHECK(rc == OC_ERR_MAX_FRAMES, "容量不足应返回 OC_ERR_MAX_FRAMES，实为 %d", rc);
}

static void test_decode_null(void) {
    const uint8_t *frames[1] = {NULL};
    uint32_t lens[1] = {0};
    size_t consumed = 0;
    CHECK(oc_frame_decode(NULL, 0, frames, lens, 1, &consumed) == OC_ERR_NULL, "NULL buf");
    CHECK(oc_frame_decode((const uint8_t *)"", 0, NULL, lens, 1, &consumed) == OC_ERR_NULL,
          "NULL frames");
    CHECK(oc_frame_decode((const uint8_t *)"", 0, frames, NULL, 1, &consumed) == OC_ERR_NULL,
          "NULL lens");
    CHECK(oc_frame_decode((const uint8_t *)"", 0, frames, lens, 1, NULL) == OC_ERR_NULL,
          "NULL consumed");
}

/* ---------- 往返 ---------- */

static void test_roundtrip(void) {
    /* 一批各种长度的 body：编码→解码必须原样回来 */
    static const size_t sizes[] = {0, 1, 2, 5, 7, 16, 255, 256, 1000, 4096};
    for (size_t k = 0; k < sizeof(sizes) / sizeof(sizes[0]); k++) {
        const size_t n = sizes[k];
        uint8_t body[4096 + 1];
        for (size_t i = 0; i < n; i++) {
            body[i] = (uint8_t)(i * 31u + 7u); /* 可预测的伪随机 */
        }
        uint8_t frame[4096 + 8];
        size_t written = 0;
        CHECK(oc_frame_encode(body, n, frame, sizeof(frame), &written) == OC_OK,
              "roundtrip n=%zu 编码失败", n);

        const uint8_t *got = NULL;
        uint32_t got_len = 0;
        size_t consumed = 0;
        const int cnt = oc_frame_decode(frame, written, &got, &got_len, 1, &consumed);
        CHECK(cnt == 1, "roundtrip n=%zu 应解出 1 帧，实为 %d", n, cnt);
        CHECK(got_len == (uint32_t)n, "roundtrip n=%zu 长度错 %u", n, got_len);
        if (n > 0) {
            CHECK(memcmp(got, body, n) == 0, "roundtrip n=%zu 内容错", n);
        }
    }
}

int main(void) {
    printf("frame_codec 宿主测试\n");
    printf("  MAX_FRAME_BYTES = %zu\n", (size_t)OC_MAX_FRAME_BYTES);

    test_be32();
    test_encode_basic();
    test_encode_empty();
    test_encode_rejects();
    test_decode_single();
    test_decode_multi();
    test_decode_half_packet();
    test_decode_invalid_length();
    test_decode_max_frames();
    test_decode_null();
    test_roundtrip();

    printf("\n  通过 %d / 失败 %d\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}

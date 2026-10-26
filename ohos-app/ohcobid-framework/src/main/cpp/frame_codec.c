/*
 * 帧编解码 · 原生实现
 *
 * 规格：[4 字节大端长度][UTF-8 body]，MAX_FRAME_BYTES = 1 << 20。
 * 与 ArkTS 的 encodeFrame / FrameReader、Python 的 pack/unpack_from(">I") 三方一致。
 */
#include "frame_codec.h"

void oc_write_be32(uint8_t *dst, uint32_t value) {
    dst[0] = (uint8_t)((value >> 24) & 0xFFu);
    dst[1] = (uint8_t)((value >> 16) & 0xFFu);
    dst[2] = (uint8_t)((value >> 8) & 0xFFu);
    dst[3] = (uint8_t)(value & 0xFFu);
}

uint32_t oc_read_be32(const uint8_t *src) {
    return ((uint32_t)src[0] << 24) | ((uint32_t)src[1] << 16) |
           ((uint32_t)src[2] << 8) | (uint32_t)src[3];
}

int oc_frame_encode(const uint8_t *body, size_t body_len,
                    uint8_t *out, size_t out_cap, size_t *out_len) {
    if (body == NULL || out == NULL || out_len == NULL) {
        return OC_ERR_NULL;
    }
    if (body_len > OC_MAX_FRAME_BYTES) {
        return OC_ERR_OVERFLOW;
    }
    const size_t need = OC_HEADER_BYTES + body_len;
    if (out_cap < need) {
        return OC_ERR_TOO_SMALL;
    }
    oc_write_be32(out, (uint32_t)body_len);
    if (body_len > 0) {
        /* 用下标循环拷贝：比 memcpy 慢不了多少，但不需要 <string.h>，
         * 也让这层在最小 libc 环境（如裸机/RTOS 侧）照样能编。 */
        for (size_t i = 0; i < body_len; i++) {
            out[OC_HEADER_BYTES + i] = body[i];
        }
    }
    *out_len = need;
    return OC_OK;
}

int oc_frame_decode(const uint8_t *buf, size_t buf_len,
                    const uint8_t **frames, uint32_t *frame_lens,
                    size_t max_frames, size_t *consumed) {
    if (buf == NULL || frames == NULL || frame_lens == NULL || consumed == NULL) {
        return OC_ERR_NULL;
    }

    size_t offset = 0;
    size_t count = 0;

    while (buf_len - offset >= OC_HEADER_BYTES) {
        const uint32_t length = oc_read_be32(buf + offset);
        if ((size_t)length > OC_MAX_FRAME_BYTES) {
            /* 帧长度非法：说明字节流已经错位，继续切只会切出垃圾。
             * 直接报错，让上层断开重连 —— 比"猜一个长度继续"安全。 */
            *consumed = offset;
            return OC_ERR_OVERFLOW;
        }
        if (buf_len - offset - OC_HEADER_BYTES < (size_t)length) {
            break; /* 半包：留到下一次 */
        }
        if (count >= max_frames) {
            *consumed = offset;
            return OC_ERR_MAX_FRAMES;
        }
        frames[count] = buf + offset + OC_HEADER_BYTES;
        frame_lens[count] = length;
        count++;
        offset += OC_HEADER_BYTES + (size_t)length;
    }

    *consumed = offset;
    return (int)count;
}

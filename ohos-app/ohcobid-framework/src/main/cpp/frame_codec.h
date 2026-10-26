/*
 * 帧编解码 · 原生实现
 *
 * 规格与 ArkTS (DSoftBusGateway.ets) 和 Python (src/ohcobid/transport/base.py) 完全一致：
 *   [4 字节大端无符号长度][UTF-8 body]
 *   MAX_FRAME_BYTES = 1 << 20
 *
 * 为什么这层适合下沉到 C：它是纯字节搬运 —— 读 4 字节、转大端、memcpy。
 * JSON 的序列化/反序列化仍在 ArkTS 侧（那边有现成的 JSON 实现），
 * **C 只负责分帧**，边界清楚，没有第三方依赖。
 */
#ifndef OHCOBID_FRAME_CODEC_H
#define OHCOBID_FRAME_CODEC_H

#include <stddef.h>
#include <stdint.h>

/** 必须与 ArkTS 的 MAX_FRAME_BYTES、Python 的同名常量一致。 */
#define OC_MAX_FRAME_BYTES ((size_t)1 << 20)

/** 长度头固定 4 字节。 */
#define OC_HEADER_BYTES 4

#ifdef __cplusplus
extern "C" {
#endif

/** 错误码 */
#define OC_OK 0
#define OC_ERR_NULL (-1)
#define OC_ERR_OVERFLOW (-2)      /**< 单帧超过 OC_MAX_FRAME_BYTES */
#define OC_ERR_TOO_SMALL (-3)     /**< 输出缓冲放不下整帧 */
#define OC_ERR_MAX_FRAMES (-4)    /**< frames 容量不够 */

/**
 * 编码：把 body 包成 `[4 字节大端长度][body]`。
 *
 * 写进调用方给的 out 缓冲，不分配内存 —— 谁分配谁释放，跨语言边界上不搞所有权转移。
 *
 * @param out_cap   out 的容量，至少要 OC_HEADER_BYTES + body_len
 * @param out_len   成功时写入实际写出的字节数
 * @return OC_OK 或负错误码
 */
int oc_frame_encode(const uint8_t *body, size_t body_len,
                    uint8_t *out, size_t out_cap, size_t *out_len);

/**
 * 解码：从连续缓冲里切出所有完整帧。
 *
 * 帧体指针指向 buf 内部，**不拷贝** —— 调用方拿到的是一组视图。
 * 未成帧的尾巴不算进来；已消费的字节数通过 consumed 返回，
 * 调用方据此把尾巴留到下一次 feed（这就是 ArkTS 侧 carry 缓冲的等价物）。
 *
 * @param max_frames  frames / frame_lens 的容量
 * @param consumed    成功时写入已消费的字节数（可能小于 buf_len，表示有半包）
 * @return 帧数（>=0）或负错误码
 */
int oc_frame_decode(const uint8_t *buf, size_t buf_len,
                    const uint8_t **frames, uint32_t *frame_lens,
                    size_t max_frames, size_t *consumed);

/** 把 4 字节写成大端。抽出来是为了能被单元测试单独覆盖。 */
void oc_write_be32(uint8_t *dst, uint32_t value);

/** 从 4 字节读大端。 */
uint32_t oc_read_be32(const uint8_t *src);

#ifdef __cplusplus
}
#endif

#endif /* OHCOBID_FRAME_CODEC_H */

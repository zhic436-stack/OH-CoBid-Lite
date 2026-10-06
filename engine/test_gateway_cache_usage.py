"""CACHE_USAGE_NORMALIZATION_AUDIT 的验收（用户 2026-09-27 裁定 A）。

目标只有一句：**明确的 0 保持 0；缺失必须保持 unknown/None，绝不能默认成 0。**

背景：`gateway.normalize` 原先读 `usage.prompt_tokens_details.cached_tokens` 并 `or 0`，
于是"供应商根本没报这个字段"被规范化成 `cached=0`，与项目一直坚持的 unknown ≠ 0 冲突。
而 DeepSeek 官方 Chat Completions schema 同时定义
`usage.prompt_tokens_details.cached_tokens` 与 `usage.prompt_cache_hit_tokens` /
`prompt_cache_miss_tokens`（且 `prompt_tokens = hit + miss`），
所以修复必须**兼容两种来源**，而不是绑死单一供应商字段。

★ 全部离线，不调用任何真实 API。
"""

import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import gateway                      # noqa: E402

ENTRY = {"provider": "p", "model": "m", "family": "f"}


def _payload(usage):
    return {"choices": [{"message": {"content": "c"}}], "usage": usage}


def _norm(usage):
    return gateway.normalize(_payload(usage), dict(ENTRY), 1)


# ---------------- 1. 明确 0 保持 0 ----------------


def test_explicit_zero_stays_zero():
    env = _norm({"prompt_tokens": 100, "completion_tokens": 5,
                 "prompt_tokens_details": {"cached_tokens": 0}})
    assert env["usage"]["cached"] == 0, "明确返回 0 必须保持 0（0 是一个结论，不是缺失）"
    assert env["usage_detail"]["source"] == "prompt_tokens_details.cached_tokens"
    assert env["usage_detail"]["consistency"]["verdict"] == "OK"
    assert env["usage_detail"]["present"]["prompt_tokens_details.cached_tokens"] is True


# ---------------- 2. 明确 >0 取原值 ----------------


def test_explicit_positive_value_is_preserved():
    env = _norm({"prompt_tokens": 100, "completion_tokens": 5,
                 "prompt_tokens_details": {"cached_tokens": 64}})
    assert env["usage"]["cached"] == 64
    assert env["usage_detail"]["values"]["prompt_tokens_details.cached_tokens"] == 64


# ---------------- 3. DeepSeek 根字段（只有 hit）正确映射 ----------------


def test_deepseek_root_hit_field_only_is_mapped():
    env = _norm({"prompt_tokens": 100, "completion_tokens": 5,
                 "prompt_cache_hit_tokens": 32, "prompt_cache_miss_tokens": 68})
    assert env["usage"]["cached"] == 32, "只有根字段时也必须取到，不许因为缺 details 就记 0"
    assert env["usage_detail"]["source"] == "prompt_cache_hit_tokens"
    assert env["usage_detail"]["consistency"]["verdict"] == "OK"
    assert env["usage_detail"]["consistency"]["checks"]["prompt_tokens_eq_hit_plus_miss"] is True


# ---------------- 4. 两类字段全缺失 ⇒ unknown，不是 0 ----------------


def test_all_cache_sources_missing_is_unknown_not_zero():
    env = _norm({"prompt_tokens": 100, "completion_tokens": 5})
    assert env["usage"]["cached"] is None, "缺失必须是 None/unknown，绝不能是 0"
    assert env["usage"]["cached"] != 0
    assert env["usage_detail"]["source"] is None
    assert env["usage_detail"]["consistency"]["verdict"] == "UNKNOWN"
    assert env["usage_detail"]["present"]["prompt_tokens_details.cached_tokens"] is False


def test_present_but_null_is_partial_not_zero():
    env = _norm({"prompt_tokens": 100, "completion_tokens": 5,
                 "prompt_tokens_details": {"cached_tokens": None}})
    assert env["usage"]["cached"] is None
    assert env["usage_detail"]["consistency"]["verdict"] == "PARTIAL"
    assert "prompt_tokens_details.cached_tokens" in env["usage_detail"]["consistency"]["present_but_null"]


# ---------------- 5. 两种来源冲突 ⇒ 被发现，不静默择一 ----------------


def test_conflicting_sources_are_detected_not_silently_resolved():
    env = _norm({"prompt_tokens": 100, "completion_tokens": 5,
                 "prompt_tokens_details": {"cached_tokens": 64},
                 "prompt_cache_hit_tokens": 8})
    assert env["usage"]["cached"] is None, "冲突时不许静默选一个"
    assert env["usage_detail"]["consistency"]["verdict"] == "INCONSISTENT"
    assert env["usage_detail"]["consistency"]["problem_kind"] == gateway.CACHE_INCONSISTENT
    conflict = env["usage_detail"]["consistency"]["conflict"]
    assert conflict == {"prompt_tokens_details.cached_tokens": 64,
                        "prompt_cache_hit_tokens": 8}
    # 调用本身仍然成功 —— 这是"记录不一致"，不是"调用失败"
    assert env["ok"] is True


def test_agreeing_sources_are_not_flagged():
    env = _norm({"prompt_tokens": 100, "completion_tokens": 5,
                 "prompt_tokens_details": {"cached_tokens": 32},
                 "prompt_cache_hit_tokens": 32})
    assert env["usage"]["cached"] == 32
    assert env["usage_detail"]["consistency"]["verdict"] == "OK"


def test_miss_token_sum_mismatch_is_recorded():
    env = _norm({"prompt_tokens": 100, "completion_tokens": 5,
                 "prompt_cache_hit_tokens": 32, "prompt_cache_miss_tokens": 1})
    assert env["usage_detail"]["consistency"]["checks"]["prompt_tokens_eq_hit_plus_miss"] is False
    # 只记录，不改写读数（不扩展新的 cache analytics）
    assert env["usage"]["cached"] == 32


# ---------------- 6. 其他 provider 归一化不回归 ----------------


def test_other_provider_shapes_do_not_regress():
    # 纯 OpenAI 风格、无缓存字段
    env = _norm({"prompt_tokens": 11, "completion_tokens": 2})
    assert env["usage"]["input"] == 11 and env["usage"]["output"] == 2
    assert env["content"] == "c" and env["ok"] is True
    # prompt_tokens_details 为 list 形状（Azure 风格）
    env2 = _norm({"prompt_tokens": 11, "completion_tokens": 2,
                  "prompt_tokens_details": [{"cached_tokens": 4}]})
    assert env2["usage"]["cached"] == 4
    # 字符串数字
    env3 = _norm({"prompt_tokens": 11, "completion_tokens": 2,
                  "prompt_cache_hit_tokens": "7"})
    assert env3["usage"]["cached"] == 7
    # 非法类型不得变成 0
    env4 = _norm({"prompt_tokens": 11, "completion_tokens": 2,
                  "prompt_cache_hit_tokens": "abc"})
    assert env4["usage"]["cached"] is None


def test_normalize_still_fails_closed_on_bad_shape():
    with pytest.raises(gateway.GatewayError) as e:
        gateway.normalize({"error": {"message": "x"}}, dict(ENTRY), 1)
    assert e.value.kind == gateway.KIND_BAD_SHAPE
    with pytest.raises(gateway.GatewayError) as e2:
        gateway.normalize({"choices": []}, dict(ENTRY), 1)
    assert e2.value.kind == gateway.KIND_EMPTY


def test_cache_usage_helper_is_pure_and_offline():
    """helper 本身不发网络请求：直接喂 usage dict 即可。"""
    cached, detail = gateway.cache_usage({"prompt_cache_hit_tokens": 5,
                                          "prompt_cache_miss_tokens": 5,
                                          "prompt_tokens": 10})
    assert cached == 5 and detail["source"] == "prompt_cache_hit_tokens"

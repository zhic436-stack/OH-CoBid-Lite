# 卡 01 · vLLM + SGLang —— Token Efficiency / Cache Discipline

**证据等级**：vLLM `kv_cache_utils` / `block_pool` / `scheduler` 源码 = **SOURCE VERIFIED**；vLLM `docs/design/prefix_caching.md` = **DOC VERIFIED**；SGLang `radix_cache.py` / `schedule_policy.py` = **SOURCE VERIFIED**；供应商侧真实命中率与计价 = **UNVERIFIED**

## 1. 真正解决什么问题

把「Agent 怎么组织 prompt 才能让供应商 prefix cache 命中」变成**字节级可设计的约束**：缓存只认**从第 0 个 token 起**的连续相同前缀，早段任一字节变动，其后全部作废。

## 2. 核心机制（带源码路径 / 类 / 函数）

- `vllm/v1/core/kv_cache_utils.py::hash_block_tokens(hash_fn, parent_block_hash, curr_block_token_ids, extra_keys)` —— 块哈希 = 父块哈希 + 本块 token + 额外键，**递归链式**；`get_request_block_hasher` docstring 原话 "chained over the full prefix"。位置变化 ⇒ 哈希变化 ⇒ miss。
- 同文件 `generate_block_hash_extra_keys()`：命名空间键 = lora / mm / `cache_salt`（多租户隔离）。
- `vllm/v1/core/block_pool.py::get_cached_block()` —— **任一分组 miss 即整体返回 None**；`evict_blocks()` 把块摘出哈希表（`ref_cnt>0` 只摘不还）。
- `vllm/v1/core/sched/scheduler.py::_get_local_prefix_cache_hit` → `get_computed_blocks()`；另有 `prefix_replay_tokens` 分支：命中长度 ≤ 重放窗口时**主动放弃命中**（证明「短命中可为零收益」）。
- `docs/design/prefix_caching.md`：Note 1 "We only cache full blocks"；默认 sha256；`--prefix-caching-hash-algo`。
- `sglang/.../mem_cache/radix_cache.py`：`RadixKey(__len__/page_aligned/child_key)`、`TreeNode`、`RadixCache.match_prefix → _match_prefix_helper`（按 page 对齐的 child_key 走树，命中止于段中则 `_split_node` 分裂）、`insert/_insert_helper`、`evict`、`inc/dec_lock_ref`。`match_prefix` docstring 明说 extra_key 不同者 "never share prefix nodes"。
- `sglang/.../managers/schedule_policy.py`：`CacheAwarePolicy` = LPM / DFS_WEIGHT / HRRN / SHORTEST_PREFILL_FIRST；`_sort_by_longest_prefix()` 按 `-r.num_matched_prefix_tokens` 排等待队列；`_compute_prefix_matches()` 的 in-batch 逻辑（`IN_BATCH_PREFIX_CACHING_CHECK_THRESHOLD`）：多请求共享同一小前缀时**只先调度一个**去把缓存捂热。

## 3. 实际访问过的 URL + 文件

- raw.githubusercontent.com/vllm-project/vllm/main/vllm/v1/core/kv_cache_utils.py（KVCacheBlock / FreeKVCacheBlockQueue / hash_block_tokens / generate_block_hash_extra_keys / get_request_block_hasher）
- .../vllm/v1/core/block_pool.py（get_cached_block / evict_blocks）
- .../vllm/v1/core/sched/scheduler.py（_get_local_prefix_cache_hit / _reserve_prefill_lookahead / prefix_replay_tokens）
- raw.githubusercontent.com/vllm-project/vllm/main/docs/design/prefix_caching.md
- raw.githubusercontent.com/sgl-project/sglang/main/python/sglang/srt/mem_cache/radix_cache.py
- .../python/sglang/srt/managers/schedule_policy.py
- 本地 `D:\CoBid-Desk\worker_runtime.py:38-57`（SYS_WORKER）、`:269-321`（growing messages 循环）
- `docs.vllm.ai` 官方站被 Cloudflare 挡下，改用仓库内 md

## 4. 可借机制

1. **常数前缀纪律**（补 P1-C 缺口）：`worker_runtime.py:269` 把稳定合同与动态观察混在同一数组 —— 改为 7 层布局，①②③ 恒定字节。落 `worker_runtime.py` + 新增 `context_pack.py`。
2. **只准尾部追加**：一切易变字段（step / board / 预算 / 已改文件）只进 ④，绝不进 ①②③。
3. **观察摘要化 + 引用化**：⑤ 只留最近 N 条原文，更早的降为 `{step, action, sha256(result), 一行摘要, artifact_ref}`（⑥）。直接砍 Worker 多步膨胀。
4. **前缀亲和调度**（借 `_sort_by_longest_prefix` 与 in-batch）：同 family / 同 ① 的调用成组连续派发；冷缓存时先派一个暖前缀。落 `planner_dispatch.py`；只对 worker 生效，不碰审阅配对。
5. **本地前缀模拟器**（借 radix tree 思想，作**诊断**不作控制）：纯标准库 radix tree 对 CoBid 自产 prompt 算 prefix-stability ratio。落新增 `prefix_diag.py`。

### Context Pack / Prompt Layout 草案

| 层 | 内容 | 变化频率 |
|---|---|---|
| ① Immutable Prefix | VDC 协议、动作协议 schema、Evidence 契约、验收契约；跨角色/跨步恒定，带版本号 | 全 run 恒定 |
| ② Role/Family Prefix | 角色文本 + family 立场；整个 run 内按 (role, family) 恒定 | 按 (role,family) 恒定 |
| ③ Task Context Pack | task objective、Task contract、可改资源清单、验收命令、Plan Lock 切片 | 单任务内恒定、只读 |
| ④ Current Working State | step、board 状态、剩余预算、程序推导的已改资源、本任务未决异议 | 每步变，**结构化且有界**，禁止自由文本 |
| ⑤ Observation Tail | 最近 N 条观察原文 + 更早条目的 `{sha256, 摘要, ref}` | 每步变 |
| ⑥ External Artifact Reference | 路径 + sha256 + 行区间；除 `read_file` 外一律不内联文件正文 | 按需 |
| ⑦ 不应重复注入 | event log、他人 transcript、盲审期间他族输出、已给过的文件正文、别的任务的 Objection Ledger、历史 run 记录 | — |

**排序约束**：② 必须排在 ① 之后，使 ① 可跨角色共享。

### 量化指标

- input token / 完成任务 = Σprompt_tokens ÷ DONE 数（现基线：单任务 ≈ 12288 × 步数）
- token / 成功工具动作 = Σprompt_tokens ÷ 实际执行且 passed 的动作数
- token / 被验证的异议 = Σprompt_tokens(P1-D) ÷ ledger 中 VALIDATED 数（现基线 5324/次）
- repeated-context ratio = Σ每步重复出现字节 ÷ Σ每步 prompt 总字节（按行哈希去重统计）
- memo hit rate = P0 台账命中步数 ÷ 总模型调用步数（**仅 0 token 复用才算命中**）
- estimated prefix-stability ratio = 本地 radix tree 最长公共前缀 token ÷ 该次 prompt token，按 (family, role) 分层报
- **memo hit rate 与 estimated prefix-stability ratio 必须分开报，禁止合并成一个「缓存命中率」**

## 5. 不借机制

1. vLLM `BlockPool` / `FreeKVCacheBlockQueue` / 块表 / 逐出：我们不做推理，KV 块与显存管理对 CoBid 零收益，纯重造。
2. SGLang `page_size` / `page_aligned` / bigram view：与供应商真实分块策略耦合且不可观测，照它对齐是猜。
3. 把 prefix-cache 亲和当**选人 / 配对**依据（谁和谁一起跑、谁审谁）：侵蚀 I1 异构与 I4 盲审，且让「便宜」成为配对理由 —— 判不可借。

## 6. 与 CoBid 当前状态的差距

1. `worker_runtime.py:269-320`：messages 一次构造后每步 `append(assistant)` + `append(user 观察)`，第 k 步重发前 k−1 步全文 —— 12288 input 的主因。`SYS_WORKER(:38-57)` 本身已是稳定文本，结构上**只差「不增长」**。
2. P0 台账 key = `sha256(step+agent+model+family+messages)` 是**结果级全等备忘**，与供应商**token 级前缀块**是两层，**绝不可合并计数或互相顶替**：前者 0 次调用，后者照常调用、只省 prefill、不省下单价（除非供应商按缓存读计价）。做 context packing 后必须对**打包后的 messages** 取 key，并单独记录 pack 版本，否则 resume 误判。
3. 缺常数前缀的版本号与前缀稳定性指标（改一次 system 文本 = 全库缓存作废，需可追溯）。

## 7. token 影响

**高**，且**不增加 LLM 调用次数**（纯重排 + 摘要化 + 成组派发；调用数不变或减少）。

## 8. 异构性影响

**低风险，但有一个真陷阱** —— 若为提命中率让所有 family 共用同一 Context Pack，就把 ③④⑤ 同质化了。规则：**只在「共享不牺牲信息不对称」处共享**；① 只放协议/合同（合法动作、证据契约），绝不放推理立场；② 承载角色 + family 立场；盲审期间 ③④⑤ 必须逐 Agent 独立。

## 9. 落到模块

`worker_runtime.py`（改循环）、新增 `context_pack.py`（7 层布局 + 打包 key）、`run_store.py`（memo 与 pack 版本分层记录）、`planner_dispatch.py`（前缀亲和成组派发）、新增 `prefix_diag.py`（离线前缀稳定性度量）。

## 10. UNVERIFIED

1. 各供应商真实缓存块大小 / 命中折扣 / 是否按缓存读计价；
2. 供应商对「中间插入」是否也做部分匹配（是 radix 而非纯 hash）；
3. vLLM 官方文档站被 Cloudflare 拦截，机制描述以仓库内 `docs/design/prefix_caching.md` 为准，未与网页版交叉核对；
4. `prefix_replay_tokens` 的具体取值与是否默认开启。

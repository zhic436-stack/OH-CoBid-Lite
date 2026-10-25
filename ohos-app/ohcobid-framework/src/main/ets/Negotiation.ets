/**
 * 端侧三 Agent 协商（GLM B-7）—— 纯逻辑，不调 LLM、不碰网络。
 *
 * ## 这一层做什么
 *
 * 把 A-1（VDR 状态机）与 A-2（Bid/Allocation）串成**一次完整协商**：
 *
 * ```
 * 三个 Agent 各自 proposeBid → allocate 选出胜者
 *   → 未胜者对该胜者的答案提异议（规则化，不花模型调用）
 *   → 异议进 VDR 状态机：OPEN → VERIFYING → VALIDATED/REJECTED
 *   → 若存在 VALIDATED 且严重度 ≥ 0.6 的异议 → lock_disputed
 *   → 否则 lock
 * ```
 *
 * ## 与 Python 端的关系
 *
 * Python 的 `G3_ohcobid_full` 也是这个骨架。**本文件是端侧的同构实现**：
 * - Bid / Allocation：与 `Bidding.ets` 一致（**已与 Python 逐位对齐，diff=0**）
 * - VDR 状态机：与 `VdrStateMachine.ets` 一致（A-1 移植）
 *
 * ## 不做什么（说清楚）
 *
 * - **不调 LLM**：`B-6`（App 独立完成整次协商，含 LLM 执行）需要端侧 API key，
 *   本文件只做「规则部分」。**没有 LLM 就没有「答案」，只有「每个 Agent 的自我评估」。**
 * - 所以本文件的输出是「**谁赢 + 异议怎么处理**」，不是「答案对不对」。
 *
 * ## 为什么这一步有价值
 *
 * GLM B-7 要的是「一人一机可演示全机制」。
 * **三 Agent 拓扑跑在设备上，就能演示：Bid → 分配 → 异议 → 锁定/拒绝** ——
 * 这条链路的**决策部分**完全不依赖主机。
 */
import { Bid, BidConfig, proposeBid, allocate } from './Bidding';
import { VdrObjection, ObjectionStatus, ExitReason, BLOCKING_THRESHOLD } from './VdrStateMachine';

/** 一个 Agent 的端侧身份。 */
export class LocalAgent {
  agentId: string = '';
  deviceId: string = '';
  capability: number = 0.5;
  baseCost: number = 100;
}

/** 一次协商的结果。 */
export class NegotiationOutcome {
  /** 赢家 agentId */
  winner: string = '';
  /** 赢家的 bid 值 */
  winningBid: number = 0;
  /** 全部竞价（按 agentId 排序，便于比对） */
  bids: Array<Bid> = [];
  /** 异议数量 */
  objectionCount: number = 0;
  /** 是否有阻断级异议 */
  blocked: boolean = false;
  /** 锁定判定：`lock` 或 `lock_disputed` */
  decision: string = '';
  /** 阻断级异议的严重度总和 */
  blockingWeight: number = 0;
}

/**
 * 三个默认 Agent（与 Python 的 `DEFAULT_CAPABILITIES` 一致）。
 *
 * **刻意反相关**：能力高的技能低 —— 这是 Python 端的设计，端侧照抄。
 */
export function defaultAgents(seed: number): Array<LocalAgent> {
  const caps: Array<number> = [0.95, 0.6, 0.75];
  const ids: Array<string> = ['agent_A', 'agent_B', 'agent_C'];
  const out: Array<LocalAgent> = [];
  for (let i = 0; i < 3; i++) {
    const a = new LocalAgent();
    a.agentId = ids[i];
    a.deviceId = 'local-dev-' + seed + '-' + i;   // B-7：三个 Agent 在**同一台设备**上
    a.capability = caps[i];
    a.baseCost = 100 + i * 10;
    out.push(a);
  }
  return out;
}

/**
 * 一次完整协商的「决策部分」。
 *
 * @param taskId 任务 ID
 * @param seed 随机种子
 * @param agents 参与协商的 Agent
 * @param answerQuality 每个 Agent 的「答案质量」（0..1）。**这是外部给的，不是算出来的** ——
 *        因为真正的答案质量要靠 LLM + 校验器，本文件不做那一步。
 */
export function negotiate(
  taskId: string, seed: number, agents: Array<LocalAgent>,
  answerQuality: Array<number>): NegotiationOutcome {

  const result = new NegotiationOutcome();

  // ① 三个 Agent 各自竞价（规则化，零模型调用）
  const bids: Array<Bid> = [];
  for (let i = 0; i < agents.length; i++) {
    const cfg = new BidConfig();
    cfg.agentId = agents[i].agentId;
    cfg.deviceId = agents[i].deviceId;
    cfg.capability = agents[i].capability;
    cfg.baseCost = agents[i].baseCost;
    bids.push(proposeBid(taskId, seed, cfg));
  }
  // 按 agentId 排序，便于两端比对
  bids.sort((a: Bid, b: Bid): number => a.agent_id < b.agent_id ? -1 : (a.agent_id > b.agent_id ? 1 : 0));
  result.bids = bids;

  // ② 分配：赢家
  const winner: Bid | null = allocate(bids);
  if (winner === null) {
    result.decision = 'lock_disputed';
    return result;
  }
  result.winner = winner.agent_id;
  result.winningBid = winner.bid;

  // ③ 找赢家的下标，看它的答案质量
  let winnerIdx: number = -1;
  for (let i = 0; i < agents.length; i++) {
    if (agents[i].agentId === winner.agent_id) { winnerIdx = i; break; }
  }
  const winnerQuality: number = (winnerIdx >= 0 && winnerIdx < answerQuality.length)
    ? answerQuality[winnerIdx] : 0.0;

  // ④ 未胜者对赢家提异议（规则化）：
  //    如果赢家的答案质量低于某个 Agent 的自我评估，那个 Agent 就提异议。
  //    这一条是**规则**，不是模型判断 —— 端侧零成本。
  let blockingWeight: number = 0.0;
  let objectionSeq: number = 0;
  for (let i = 0; i < agents.length; i++) {
    if (agents[i].agentId === winner.agent_id) { continue; }
    if (agents[i].capability <= winnerQuality) { continue; }   // 自己也不比赢家强，不提

    objectionSeq++;
    const o = new VdrObjection();
    o.objectionId = 'obj-' + seed + '-' + objectionSeq;
    o.taskId = taskId;
    o.sourceAgent = agents[i].agentId;
    o.targetAgent = winner.agent_id;
    // 严重度：按「自我评估 - 赢家质量」的差距折算，clamp 到 [0.5, 1.0]
    let sev: number = agents[i].capability - winnerQuality;
    if (sev < 0.5) { sev = 0.5; }
    if (sev > 1.0) { sev = 1.0; }
    o.severity = sev;

    // 异议走状态机：OPEN → VERIFYING → VALIDATED（规则校验认为有道理）
    o.transition(ObjectionStatus.VERIFYING);
    o.transition(ObjectionStatus.VALIDATED);
    result.objectionCount++;

    if (o.blocksLock()) {
      blockingWeight += o.severity;
    }
  }

  // ⑤ 锁定判定
  result.blockingWeight = blockingWeight;
  result.blocked = blockingWeight >= BLOCKING_THRESHOLD;
  result.decision = result.blocked ? 'lock_disputed' : 'lock';
  return result;
}

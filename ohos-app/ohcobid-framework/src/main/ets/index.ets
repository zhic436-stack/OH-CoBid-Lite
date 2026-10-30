/**
 * OH-CoBid 协商框架 · HarmonyOS 侧传输层
 *
 * 这一层与业务无关：它只负责把协商报文从一个进程/一台设备送到另一个，
 * 并把收到的帧原样交给调用方。上层（应用、实验、控制台）不需要知道底下走的是
 * loopback 还是软总线。
 *
 * 出口只有四个类和一个函数，见下方 export。
 */
export { BridgeServer, DeviceRoster, FrameReader, SessionHub, encodeFrame, ReplyFrame } from './DSoftBusGateway';
// 统一日志（D-20）
export { logE, logI, logW, LOG_DOMAIN } from './Log';

// VDR 状态机（A-1）
export { ObjectionStatus, ExitReason, IllegalTransition, VdrObjection, VdrObjectionPayload, BLOCKING_THRESHOLD, MAX_ROUNDS, RESOLUTION_BUDGET } from './VdrStateMachine';

// Bid / Calibration（A-2）
export { proposeBid, allocate, Bid, BidConfig, DeterministicRng, BID_JITTER, CONFIDENCE_JITTER } from './Bidding';

// MT19937（A-4 前置）
export { Mt19937 } from './Mt19937';

// 端侧规则校验器：让设备自己判答案（评审第 13 条）
export { AnswerVerdict, AnswerFault, TaskRule, KnapsackItem, verifyAnswer, canJudge, answerTagOf } from './AnswerValidator';

// **演示向量 —— 只有这一份**：App 演示页与 Node 测试都从这里取
export { DEMO_TASK_ID, DEMO_CAPACITY, DEMO_ITEMS, DEMO_OPTIMAL_VALUE, DEMO_ANSWERS, demoRule } from './DemoVectors';
export { GREEDY_SENTINEL } from './DemoVectors';

// **端侧策略：设备自己算答案**（贪心，故意不保证最优）
export { StrategyResult, greedyKnapsack, strategyAnswerText } from './Strategy';

// **端侧消息完整性：HMAC-SHA256 + 时间窗 + nonce 去重**（toy key，非安全设计）
export { SignedEnvelope, AuthVerdict, NonceLedger, DEMO_TOY_KEY, WINDOW_SECONDS,
  canonicalOf, canonicalPayload, signMessage, verifyMessage } from './MessageAuth';

// 端侧三 Agent 协商（B-7）—— 判定在设备上，异议附证据证书
export { negotiate, defaultAgents, LocalAgent, AgentAnswer, EvidenceCertificate, NegotiationOutcome } from './Negotiation';

// 应用事件（D-22/D-24）
export { reportEvent, OhcobidEvents, OhcobidEventParams, OhcobidEventInfo, APP_EVENT_DOMAIN } from './AppEvent';

// 原生层（NAPI / C）—— P1 只有自检函数，P2 起接编解码与传输
export { nativeAvailable, nativeHello, nativeAdd, codecSelfTest, nativeCodecBench, arktsCodecBench, codecSpeedup,
  nativeServerStart, nativeServerStop, nativeServerStats,
  nativeVdrReset, nativeVdrTransition, nativeVdrStatus, nativeVdrWalkthrough,
  nativeServerBench, nativeEncodeJson, nativeServerPort } from './NativeBridge';

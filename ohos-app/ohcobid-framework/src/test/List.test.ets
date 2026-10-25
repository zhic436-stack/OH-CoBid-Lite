/**
 * 框架层单元测试（hypium）—— A-1 / A-4
 *
 * `hvigor test` 给每个模块生成 `.test/testability/pages/Index.ets`，
 * 它期望 `<模块>/src/test/List.test.ets`。原来两边都没有这个文件，
 * 所以 `hvigor test` 一直 BUILD FAILED。2026-10-26 补上。
 *
 * 黄金向量取自 2026-10-26 03:31 的双设备实测日志
 * （`docs/evidence/dual-device-vdr-d24-20261026.txt`）：
 *   A: myBid=0.977282   (agent_A, capability 0.95, baseCost 100, seed 7)
 *   B: peerBid=0.934738 (agent_B, 同上)
 * 这两个数不是「应该是什么」，是**设备真的输出过什么**。
 */
import { describe, it, expect } from '@ohos/hypium';
import { Mt19937 } from '../main/ets/Mt19937';
import { proposeBid, allocate, Bid, BidConfig } from '../main/ets/Bidding';
import { VdrObjection, ObjectionStatus, IllegalTransition, BLOCKING_THRESHOLD } from '../main/ets/VdrStateMachine';

function makeCfg(agentId: string): BidConfig {
  const cfg = new BidConfig();
  cfg.agentId = agentId;
  cfg.deviceId = 'self';
  cfg.capability = 0.95;
  cfg.baseCost = 100;
  return cfg;
}

function makeObjection(id: string): VdrObjection {
  const o = new VdrObjection();
  o.objectionId = id;
  o.taskId = 'task';
  o.sourceAgent = 'agent_B';
  o.targetAgent = 'agent_A';
  return o;
}

export default function frameworkUnitTest() {
  describe('Mt19937', () => {
    it('同 seedText 同序列（确定性）', 0, () => {
      const a = new Mt19937('seed-42');
      const b = new Mt19937('seed-42');
      for (let i = 0; i < 10; i++) {
        expect(a.random()).assertEqual(b.random());
      }
    });

    it('不同 seedText 不同序列', 0, () => {
      const a = new Mt19937('seed-1');
      const b = new Mt19937('seed-2');
      let same = 0;
      for (let i = 0; i < 10; i++) {
        if (a.random() === b.random()) {
          same++;
        }
      }
      expect(same < 10).assertTrue();
    });

    it('random() 落在 [0,1)', 0, () => {
      const r = new Mt19937('range');
      for (let i = 0; i < 20; i++) {
        const v = r.random();
        expect(v >= 0 && v < 1).assertTrue();
      }
    });
  });

  describe('Bidding', () => {
    it('proposeBid 确定性：同输入同输出', 0, () => {
      const x: Bid = proposeBid('route-decision', 7, makeCfg('agent_A'));
      const y: Bid = proposeBid('route-decision', 7, makeCfg('agent_A'));
      expect(x.bid).assertEqual(y.bid);
    });

    it('黄金向量：agent_A / seed 7 → 0.977282', 0, () => {
      const b: Bid = proposeBid('route-decision', 7, makeCfg('agent_A'));
      expect(Math.abs(b.bid - 0.977282) < 1e-6).assertTrue();
    });

    it('黄金向量：agent_B / seed 7 → 0.934738', 0, () => {
      const b: Bid = proposeBid('route-decision', 7, makeCfg('agent_B'));
      expect(Math.abs(b.bid - 0.934738) < 1e-6).assertTrue();
    });

    it('allocate 选 bid 更高者', 0, () => {
      const hi: Bid = proposeBid('route-decision', 7, makeCfg('agent_A'));
      const lo: Bid = proposeBid('route-decision', 7, makeCfg('agent_B'));
      const w: Bid | null = allocate([lo, hi]);
      expect(w !== null).assertTrue();
      if (w !== null) {
        expect(w.agent_id).assertEqual(hi.agent_id);
      }
    });

    it('allocate 空数组返回 null', 0, () => {
      expect(allocate([]) === null).assertTrue();
    });
  });

  describe('VDR 状态机', () => {
    it('非法迁移抛 IllegalTransition', 0, () => {
      const o = makeObjection('T1');
      let threw = false;
      try {
        o.transition(ObjectionStatus.RESOLVED);
      } catch (e) {
        threw = e instanceof IllegalTransition;
      }
      expect(threw).assertTrue();
    });

    it('合法路径 OPEN→VERIFYING→VALIDATED', 0, () => {
      const o = makeObjection('T2');
      o.transition(ObjectionStatus.VERIFYING);
      o.transition(ObjectionStatus.VALIDATED);
      expect(o.status).assertEqual(ObjectionStatus.VALIDATED);
    });

    it('history 含初始状态且只追加', 0, () => {
      const o = makeObjection('T3');
      expect(o.history[0]).assertEqual(ObjectionStatus.OPEN);
      const n0 = o.history.length;
      o.transition(ObjectionStatus.VERIFYING);
      expect(o.history.length).assertEqual(n0 + 1);
      expect(o.history[n0]).assertEqual(ObjectionStatus.VERIFYING);
    });

    it('BLOCKING_THRESHOLD 是 0.6', 0, () => {
      expect(BLOCKING_THRESHOLD).assertEqual(0.6);
    });
  });
}

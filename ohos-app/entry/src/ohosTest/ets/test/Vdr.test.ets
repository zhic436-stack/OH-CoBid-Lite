/**
 * VDR 状态机的不变量测试（hypium）—— GLM 清单 A-1 的验收产物。
 *
 * **来源**：`src/ohcobid/protocol/vdr.py` 与 `tests/test_vdr_audit.py`。
 * 这 10 条不变量是 Python 端已经跑通过的那批，这里逐条移植到 ArkTS。
 *
 * ## 为什么这组测试重要
 *
 * VDR 的整个价值在于「**按规则必须阻断的异议不能被静默忽略**」。
 * 如果状态机可以被绕过（比如 `OPEN` 直接跳 `RESOLVED`、或 `ARCHIVED` 复活），
 * 那么「异议已解决」这个结论就不可信 —— 而项目的核心主张正是基于它。
 *
 * ## 十条不变量
 *
 * 1. 初始状态是 `OPEN`
 * 2. `OPEN` 只能到 `VERIFYING`（不能跳 `RESOLVED`）
 * 3. `OPEN → VERIFYING` 合法
 * 4. `VERIFYING → VALIDATED` 合法
 * 5. `VERIFYING → REJECTED` 合法
 * 6. `VALIDATED → RESOLVED` 与 `VALIDATED → ARCHIVED` 都合法
 * 7. `REJECTED → RESOLVED` **非法**（被驳回的异议不能直接算解决）
 * 8. `ARCHIVED` 出度为 0（**不可复活**）
 * 9. 同状态迁移**幂等**（不抛错、不记录）
 * 10. `isGenuinelyResolved` 只认 `RESOLVED` + 有 `exitReason`
 */
import { describe, it, expect } from '@ohos/hypium';
import {
  ObjectionStatus,
  ExitReason,
  IllegalTransition,
  VdrObjection,
  BLOCKING_THRESHOLD
} from '@ohcobid/framework';

/** 造一条处于指定状态的异议。 */
function objAt(status: string): VdrObjection {
  const o = new VdrObjection();
  o.objectionId = 'o1';
  o.taskId = 't1';
  o.sourceAgent = 'agent_A';
  o.targetAgent = 'agent_B';
  o.severity = 0.9;
  o.status = status;
  o.history = [];
  return o;
}

/** 断言某次迁移会抛 `IllegalTransition`。 */
function expectIllegal(o: VdrObjection, target: string): void {
  let threw: boolean = false;
  try {
    o.transition(target);
  } catch (e) {
    threw = (e as Error).name === 'IllegalTransition';
  }
  expect(threw).assertTrue();
}

export default function vdrTest() {
  describe('VdrStateMachine', () => {

    // ── I1：初始状态
    it('i1_initial_status_is_open', 0, () => {
      const o = new VdrObjection();
      expect(o.status).assertEqual(ObjectionStatus.OPEN);
      expect(o.history.length).assertEqual(0);
    });

    // ── I2：OPEN 不能跳 RESOLVED（跳过验证等于没有证据）
    it('i2_open_cannot_jump_to_resolved', 0, () => {
      expectIllegal(objAt(ObjectionStatus.OPEN), ObjectionStatus.RESOLVED);
    });

    // ── I3：OPEN → VERIFYING 合法
    it('i3_open_to_verifying_is_legal', 0, () => {
      const o = objAt(ObjectionStatus.OPEN);
      o.transition(ObjectionStatus.VERIFYING);
      expect(o.status).assertEqual(ObjectionStatus.VERIFYING);
      expect(o.history.length).assertEqual(1);
      expect(o.history[0]).assertEqual(ObjectionStatus.VERIFYING);
    });

    // ── I4：VERIFYING → VALIDATED 合法
    it('i4_verifying_to_validated_is_legal', 0, () => {
      const o = objAt(ObjectionStatus.VERIFYING);
      o.transition(ObjectionStatus.VALIDATED);
      expect(o.status).assertEqual(ObjectionStatus.VALIDATED);
    });

    // ── I5：VERIFYING → REJECTED 合法
    it('i5_verifying_to_rejected_is_legal', 0, () => {
      const o = objAt(ObjectionStatus.VERIFYING);
      o.transition(ObjectionStatus.REJECTED);
      expect(o.status).assertEqual(ObjectionStatus.REJECTED);
    });

    // ── I6：VALIDATED 可以到 RESOLVED 或 ARCHIVED
    it('i6_validated_to_resolved_and_archived', 0, () => {
      const a = objAt(ObjectionStatus.VALIDATED);
      a.transition(ObjectionStatus.RESOLVED);
      expect(a.status).assertEqual(ObjectionStatus.RESOLVED);

      const b = objAt(ObjectionStatus.VALIDATED);
      b.transition(ObjectionStatus.ARCHIVED);
      expect(b.status).assertEqual(ObjectionStatus.ARCHIVED);
    });

    // ── I7：REJECTED 不能直接到 RESOLVED
    it('i7_rejected_cannot_go_to_resolved', 0, () => {
      expectIllegal(objAt(ObjectionStatus.REJECTED), ObjectionStatus.RESOLVED);
    });

    // ── I8：ARCHIVED 出度为 0（不可复活）
    it('i8_archived_cannot_reopen', 0, () => {
      const o = objAt(ObjectionStatus.ARCHIVED);
      expectIllegal(o, ObjectionStatus.OPEN);
      expectIllegal(o, ObjectionStatus.VERIFYING);
      expectIllegal(o, ObjectionStatus.RESOLVED);
    });

    // ── I9：同状态幂等（不抛错、不记录）
    it('i9_same_status_is_idempotent', 0, () => {
      const o = objAt(ObjectionStatus.VALIDATED);
      o.transition(ObjectionStatus.VALIDATED);   // 不应抛错
      expect(o.history.length).assertEqual(0);   // 也不应记录
    });

    // ── I10：isGenuinelyResolved 只认 RESOLVED + exitReason
    it('i10_genuine_resolution_requires_reason', 0, () => {
      // 归档 ≠ 真正解决
      const archived = objAt(ObjectionStatus.VALIDATED);
      archived.transition(ObjectionStatus.ARCHIVED, ExitReason.BUDGET_EXHAUSTED);
      expect(archived.isResolved()).assertTrue();          // 与 Python 一致
      expect(archived.isGenuinelyResolved()).assertFalse(); // 但不算真的解决

      // RESOLVED 但没写原因 → 严格语义下也不算
      const noReason = objAt(ObjectionStatus.VALIDATED);
      noReason.transition(ObjectionStatus.RESOLVED);
      expect(noReason.isGenuinelyResolved()).assertFalse();

      // RESOLVED + 写了原因 → 算
      const genuine = objAt(ObjectionStatus.VALIDATED);
      genuine.transition(ObjectionStatus.RESOLVED, ExitReason.RESOLVED);
      expect(genuine.isGenuinelyResolved()).assertTrue();
    });

    // ── 附加：阻断阈值与 blocksLock
    it('i11_blocks_lock_requires_validated_and_threshold', 0, () => {
      const high = objAt(ObjectionStatus.VALIDATED);
      high.severity = 0.9;
      expect(high.blocksLock()).assertTrue();

      const low = objAt(ObjectionStatus.VALIDATED);
      low.severity = BLOCKING_THRESHOLD - 0.1;
      expect(low.blocksLock()).assertFalse();

      const notValidated = objAt(ObjectionStatus.VERIFYING);
      notValidated.severity = 1.0;
      expect(notValidated.blocksLock()).assertFalse();
    });

    // ── 附加：toPayload 字段齐全
    it('i12_payload_has_all_fields', 0, () => {
      const o = objAt(ObjectionStatus.VALIDATED);
      o.transition(ObjectionStatus.ARCHIVED, ExitReason.RISK_ACCEPTED);
      const p = o.toPayload();
      expect(p.objection_id).assertEqual('o1');
      expect(p.status).assertEqual(ObjectionStatus.ARCHIVED);
      expect(p.exit_reason).assertEqual(ExitReason.RISK_ACCEPTED);
      expect(p.history.length).assertEqual(1);
    });
  });
}

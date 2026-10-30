/*
 * **第三方应用 —— 业务与主 App 完全不同：发布审批投票。**
 *
 * 主 App 做的是「背包选品」，这个应用做的是「三个人投票决定要不要上线」。
 * 两者唯一的共同点是**同一个门控** —— 而那个门控来自一行依赖：
 *
 *     "@ohcobid/framework": "file:../../ohos-app/ohcobid-framework"
 *
 * 本文件里**没有一行协议实现、没有一处复制粘贴**：
 * 协商、端侧判定、异议、证据证书、lock_disputed 全部来自框架包。
 *
 * ## 这个业务为什么合适
 *
 * 发布审批里，**票数够不等于能上线** —— 还要看每个投票人**引用的变更单号是否真实**。
 * 一个人投「同意」但引用了一张不存在的变更单，这张票就是**无效票**：
 * 即使 2 票同意，也不能锁定上线。
 *
 * 这正是门控要拦的东西，而且和背包题毫无关系 ——
 * **证明框架不是为某一个业务定制的。**
 */

import {
  negotiate, defaultAgents, LocalAgent, AgentAnswer, TaskRule,
  NegotiationOutcome, AnswerVerdict, EvidenceCertificate,
} from '@ohcobid/framework';

/** 本次发布对应的变更单号（真实存在的那个）。 */
const REAL_CHANGE_REQUEST: string = 'CR-2026-1042';

@Entry
@Component
struct Index {
  @State decision: string = '未运行';
  @State detail: string = '';
  @State votes: string[] = [];

  /**
   * 三个人投票决定是否上线。
   *
   * 规则：每张「同意」票必须**引用真实变更单号** `CR-2026-1042`。
   * 引用别的号 = 无效票（端侧 `verifyAnswer` 判 F4）。
   */
  private runVote(): void {
    // ① 规则：票面必须引用这张变更单
    const rule = new TaskRule();
    rule.taskId = 'release-approval';
    rule.ruleId = 'string_exact';
    rule.ruleVersion = 'v1';
    rule.expected = REAL_CHANGE_REQUEST;

    // ② 三名评审（能力值不同 —— 真实团队就是异构的）
    const agents: Array<LocalAgent> = defaultAgents(3);

    // ③ 三张票：**主持评审（赢家）那张引用了不存在的变更单**
    //
    // ⚠️ 这里有个语义边界必须说清：
    // 本框架的异议**只在赢家的答案无效时触发**（`Negotiation.ets:222`）。
    // 所以要让门控拦下来，坏票必须落在**赢家**身上。
    //
    // 这在真实业务里也很自然：**主持评审引错了变更单，这份审批就不该成立** ——
    // 哪怕其他两票都对。但如果是「任何一票无效即阻断」，那是**另一种聚合规则**，
    // 本框架不提供（见 README 的边界说明）。
    //
    // 谁是赢家由竞价决定；`defaultAgents(3)` 里 agent_A 能力最高，所以它排第一。
    const texts: Array<string> = [
      'CR-2026-9999',               // **错：主持评审引用的变更单不存在**
      REAL_CHANGE_REQUEST,          // 对
      REAL_CHANGE_REQUEST,          // 对
    ];
    const answers: Array<AgentAnswer> = [];
    for (let i = 0; i < agents.length; i++) {
      const a = new AgentAnswer();
      a.agentId = agents[i].agentId;
      a.text = texts[i];
      answers.push(a);
    }

    // ④ **整套门控来自框架包** —— 本工程没有一行实现
    const out: NegotiationOutcome = negotiate('release-approval', 3, agents, answers, rule);

    // ⑤ 渲染
    this.decision = out.decision;
    const lines: Array<string> = [];
    lines.push('主持评审：' + out.winner + '（竞价 ' + out.winningBid.toFixed(3) + '）');
    lines.push('端侧判定：' + (out.judged ? '是（规则在本机跑）' : '否'));
    for (let i = 0; i < out.verdicts.length; i++) {
      const v: AnswerVerdict = out.verdicts[i];
      lines.push('  票 #' + (i + 1) + '：' + (v.ok ? '有效' : v.kind + ' —— ' + v.reason));
    }
    lines.push('异议数：' + out.objectionCount);
    for (let i = 0; i < out.evidence.length; i++) {
      const e: EvidenceCertificate = out.evidence[i];
      lines.push('  证书：rule=' + e.ruleId + '@' + e.ruleVersion + ' verdict=' + e.verdict);
    }
    lines.push(out.blocked
      ? '**不能上线** —— 有一张票引用不存在的变更单，配不上「已评审」'
      : '可以上线');
    this.detail = lines.join('\n');

    // 票面单独渲染（让评委一眼看到「业务是投票，不是背包」）
    const vs: string[] = [];
    for (let i = 0; i < texts.length; i++) {
      vs.push('评审 ' + (i + 1).toString() + '：' + texts[i]
        + (texts[i] === REAL_CHANGE_REQUEST ? '' : '   ← 变更单不存在'));
    }
    this.votes = vs;
  }

  build() {
    Column({ space: 14 }) {
      Text('发布审批 · 投票').fontSize(32).fontWeight(FontWeight.Bold)
      Text('第三方应用 · 只依赖 @ohcobid/framework 一行').fontSize(15).fontColor('#666')

      Text('本次发布对应变更单：' + REAL_CHANGE_REQUEST)
        .fontSize(17).fontColor('#12304A').width('100%').margin({ top: 10 })

      ForEach(this.votes, (v: string) => {
        Text(v).fontSize(16).width('100%')
      }, (v: string) => v)

      Button('开始投票并判定')
        .fontSize(18).width('100%').height(48).margin({ top: 10 })
        .onClick(() => { this.runVote(); })

      Text('决策：' + this.decision)
        .fontSize(22).fontWeight(FontWeight.Bold).margin({ top: 8 })
        .fontColor(this.decision === 'lock' ? '#1B7F3B' : '#B4232B')

      if (this.detail.length > 0) {
        Text(this.detail).fontSize(14).fontColor('#334E68').width('100%').margin({ top: 6 })
      }

      Text('门控、判定、异议、证据证书全部来自 @ohcobid/framework —— 本工程没有一行协议实现')
        .fontSize(12).fontColor('#7A4C00').width('100%').margin({ top: 12 })
    }
    .width('100%')
    .height('100%')
    .padding(22)
    .alignItems(HorizontalAlign.Start)
  }
}

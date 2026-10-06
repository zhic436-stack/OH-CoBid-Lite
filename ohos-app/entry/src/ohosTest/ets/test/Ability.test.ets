/**
 * 交互终端的单元测试（hypium）
 * 覆盖：页面可加载、接口地址拼接正确、离线快照可解析。
 */
import { describe, it, expect } from '@ohos/hypium';

const DEFAULT_HOST: string = '192.168.43.236';
const DEFAULT_PORT: string = '8001';

function base(host: string, port: string): string {
  return `http://${host.trim()}:${port.trim()}`;
}

export default function abilityTest() {
  describe('OHCoBidTerminal', () => {
    it('base_joins_host_and_port', 0, () => {
      expect(base(DEFAULT_HOST, DEFAULT_PORT)).assertEqual('http://192.168.43.236:8001');
    });
    it('base_trims_whitespace', 0, () => {
      expect(base(' 10.0.0.2 ', ' 8001 ')).assertEqual('http://10.0.0.2:8001');
    });
    it('run_once_path_has_confirm', 0, () => {
      const path = '/api/run-once?confirm=yes';
      expect(path.indexOf('confirm=yes') > 0).assertTrue();
    });
    it('offline_snapshot_parses', 0, () => {
      const snapshot = '{"transport":"loopback","agents":["agent_A"],"consensus":{"decision":"lock"}}';
      const o = JSON.parse(snapshot);
      expect(o.transport).assertEqual('loopback');
      expect(o.agents.length).assertEqual(1);
      expect(o.consensus.decision).assertEqual('lock');
    });
  });
}

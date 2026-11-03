/** 测试入口：聚合各测试套件 */
import abilityTest from './Ability.test';
import vdrTest from './Vdr.test';

export default function testsuite() {
  abilityTest();
  vdrTest();
}

// check-scope-exempt.js 自检：在临时工作区里放一份有问题的 超出范围.md / questions.md，断言能报出五类问题；再放一份干净的，断言通过。
// 用法：node skills/structure-spec/structure-diff/scripts/check-scope-exemptExample.js
const assert = require('assert');
const { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync } = require('fs');
const { tmpdir } = require('os');
const path = require('path');
const { spawnSync } = require('child_process');

const script = path.join(__dirname, 'check-scope-exempt.js');
function fixture(scope, questions) {
  const root = mkdtempSync(path.join(tmpdir(), 'xc-scope-'));
  mkdirSync(path.join(root, 'req'), { recursive: true });
  writeFileSync(path.join(root, 'req', 'xc_spce_info.json'), JSON.stringify({ game_id: '42360', game_name: '测试玩法', spec_info: { spec_path: 'req/测试玩法' } }));
  const diff = path.join(root, 'run', '42360', 'spec-structure', 'diff');
  mkdirSync(path.join(diff, 'modules'), { recursive: true });
  writeFileSync(path.join(diff, 'modules', '超出范围.md'), scope);
  if (questions) writeFileSync(path.join(diff, 'questions.md'), questions);
  return root;
}
const run = root => spawnSync(process.execPath, [script, '测试玩法'], { cwd: root, encoding: 'utf8' });

// 有问题的样本：S1 合规；S2 该出局却未标注；S3 真正边界疑似（含数值）已反问；S4 该出局却反问；两条范围确认；S3 的原子点又在待澄清里
const bad = fixture([
  '# 超出范围',
  '## 7.2 断线回来与操作恢复',
  '按 rules.md 排除清单直接出局：全部为重连恢复；养猪值保存由 A2589 覆盖。',
  '- **A001** 〔超出范围〕断线回来后加载已保存的养猪数 3 档。',
  '## 3.2.1 方位信息',
  '- **A002** 〔超出范围〕倒计时沿用通用模块。',
  '## 4.7 多操作状态',
  '- **A003** 〔超出范围〕重连不重开一次机会，剩余 2 秒。',
  '## 7.3 对局和回看记录',
  '- **A004** 〔超出范围〕回看时读取房规。',
  '## 7.3 对局和回看记录-规则项',
  '按 rules.md 排除清单直接出局：全部为回放房规项。',
  '- **A005** 〔超出范围〕回看时读取封顶档位。',
  '',
].join('\n'), [
  '### Q-01', '- 类别：范围确认', '- 位置：modules/超出范围.md › 4.7 多操作状态', '- 状态：待确认', '',
  '### Q-02', '- 类别：范围确认', '- 位置：modules/超出范围.md › 7.3 对局和回看记录', '- 状态：待确认', '',
  '### Q-03', '- 类别：待澄清', '- 位置：atoms.md › A003', '- 状态：待确认', '',
].join('\n'));
let result = run(bad);
let report = readFileSync(path.join(bad, 'run', '42360', 'spec-structure', 'diff', 'scope-exempt.md'), 'utf8');
assert.equal(result.status, 2, '有问题时退出码应为 2');
assert.ok(!report.includes('| 7.2 断线回来与操作恢复 | 1 | 是 |  |  | 是 | 已标注出局 |') || !/问题[\s\S]*7\.2 断线/.test(report.split('## 问题')[1]), 'S1 标注且写了覆盖关系，不应进问题表');
assert.ok(report.includes('| 3.2.1 方位信息 | 1 |  |  | 是 |  | 未处理 |'), 'S2 应判为沿用却未处理');
assert.ok(report.includes('| 3.2.1 方位信息 | 该直接出局却未标注 |'), 'S2 该出局却未标注');
assert.ok(report.includes('| 7.3 对局和回看记录 | 该直接出局却反问'), 'S4 清单命中且无疑似本玩法内容，不该反问');
assert.ok(!/问题[\s\S]*\| 7\.3 对局和回看记录-规则项 \|/.test(report.split('## 逐段判定')[1]), '前缀相同的另一段已标注出局，不能因为 S4 被反问就报它有问题');
assert.ok(report.includes('范围确认有 2 条，应合并为一题'), '范围确认多于一条要报');
assert.ok(report.includes('| 4.7 多操作状态 | 原子点 A003 同时出现在待澄清里 |'), '待澄清与范围确认重复要报');
assert.ok(report.includes('| 4.7 多操作状态 | 1 | 是 |  |  | 是 | 反问 Q-01 |'), 'S3 清单命中但含数值、无覆盖关系，属边界疑似，反问是对的，不进问题表');

// 干净样本：一段出局并写了覆盖关系，一段边界疑似合并成一题反问
const good = fixture([
  '# 超出范围',
  '## 7.2 断线回来与操作恢复',
  '按 rules.md 排除清单直接出局：全部为重连恢复；养猪值保存由 A2589 覆盖。',
  '- **A001** 〔超出范围〕断线回来后加载已保存的养猪数 3 档。',
  '## 4.7 多操作状态',
  '- **A003** 〔超出范围〕重连不重开一次机会，剩余 2 秒。',
  '',
].join('\n'), [
  '### Q-01', '- 类别：范围确认', '- 位置：modules/超出范围.md › 4.7 多操作状态', '- 状态：待确认', '',
].join('\n'));
result = run(good);
report = readFileSync(path.join(good, 'run', '42360', 'spec-structure', 'diff', 'scope-exempt.md'), 'utf8');
assert.equal(result.status, 0, `干净样本应通过，实际退出码 ${result.status}\n${report}`);
assert.ok(report.includes('无。'), '干净样本问题表应为空');

rmSync(bad, { recursive: true, force: true });
rmSync(good, { recursive: true, force: true });
console.log('check-scope-exempt 自检通过');

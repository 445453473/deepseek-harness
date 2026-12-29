// 基线健康检查总编排：结构完整性 → 基础流程能力 → 细粒度业务规则。
// 用法：node check-baseline-health.js <基线目录名>
const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');
const { ROOT, outputDir, read, loadChain } = require('./lib');

const name = process.argv[2];
if (!name) throw new Error('缺少基线目录名，例如：通用基座');
const scripts = ['check-structure.js', 'check-capabilities.js', 'check-rules.js'];
const outputs = [];
for (const script of scripts) {
  const child = spawnSync(process.execPath, [path.join(__dirname, script), name], { encoding: 'utf8' });
  process.stdout.write(child.stdout || ''); process.stderr.write(child.stderr || '');
  if (child.error) throw child.error;
  outputs.push({ script, status: child.status ?? 1 });
}
const dir = outputDir(name);
const structure = JSON.parse(read(path.join(dir, 'structure.json')));
const capabilities = JSON.parse(read(path.join(dir, 'capabilities.json')));
const rules = JSON.parse(read(path.join(dir, 'rules.json')));
const chain = loadChain(name).map(lib => path.relative(ROOT, lib.dir));
const errors = structure.errors;
const capabilityMissing = capabilities.missing;
const ruleMissing = rules.missing;
const misplaced = rules.misplaced;
const passed = !errors.length && !capabilityMissing.length && !ruleMissing.length && !misplaced.length;
const result = { baseline: name, chain, checkedAt: new Date().toISOString(), passed, structure: { errors }, capabilities: { missing: capabilityMissing }, rules: { missing: ruleMissing, misplaced } };
fs.writeFileSync(path.join(dir, 'baseline-health.json'), JSON.stringify(result, null, 2), 'utf8');
const table = (head, rows) => rows.length ? [head, head.map(() => '---').map(x => `| ${x} `).join('|') + '|', ...rows].join('\n') : '无。';
const lines = [
  '# 基线健康检查', '', `- 目标：\`knowledge/${name}/\``, `- 基线链：${chain.map(item => `\`${item}\``).join(' → ')}`,
  `- 检查时间：${result.checkedAt}`, `- 结论：${passed ? '通过' : '未通过'}`, '',
  '## 第一步 结构完整性', '', `- 结构错误：${errors.length} 条`, ...(errors.length ? errors.map(item => `- ${item}`) : ['- 通过。']), '',
  '## 第二步 基础流程能力', '', `- 能力缺失：${capabilityMissing.length} 条`,
  ...(capabilityMissing.length ? ['| 能力 ID | 阶段 | 名称 | 允许卡型 | 关键词 |', '| --- | --- | --- | --- | --- |', ...capabilityMissing.map(item => `| ${item.id} | ${item.stage} | ${item.name} | ${item.types.join(' / ')} | ${item.words.join(' / ')} |`)] : ['- 通过。']), '',
  '## 第三步 细粒度业务规则', '', `- 规则缺失：${ruleMissing.length} 条；阶段错位：${misplaced.length} 条`,
  ...(ruleMissing.length ? ['| 规则 ID | 阶段 | 卡 ID | 名称 | 说明 |', '| --- | --- | --- | --- | --- |', ...ruleMissing.map(item => `| ${item.id} | ${item.stage} | ${item.cardId} | ${item.name} | ${item.detail} |`)] : ['- 缺失检查通过。']),
  ...(misplaced.length ? ['', '| 规则 ID | 卡 ID | 预期阶段 | 实际阶段 | 名称 |', '| --- | --- | --- | --- | --- |', ...misplaced.map(item => `| ${item.id} | ${item.cardId} | ${item.expectedStage} | ${item.actualStage} | ${item.name} |`)] : ['', '- 阶段归属检查通过。']), '',
  '## 结论', '', passed ? '通过。该基线可作为变体差异工作流的候选基线。' : '未通过。结构、基础能力或细粒度规则存在缺口；必须进入基线维护流程，不能通过变体 questions.md 补写。', '',
];
fs.writeFileSync(path.join(dir, 'baseline-health.md'), lines.join('\n'), 'utf8');
console.log(`汇总：结构错误 ${errors.length}，基础能力缺失 ${capabilityMissing.length}，细粒度规则缺失 ${ruleMissing.length}，阶段错位 ${misplaced.length}`);
console.log(`报告：${path.relative(ROOT, path.join(dir, 'baseline-health.md'))}`);
if (!passed) process.exitCode = 2;

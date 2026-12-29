// 从固化的 hzmj rule-baselines 生成可审计检查点种子清单。
// 用法：node extract-hzmj-checkpoints.js
// 确定性只拆「流程列表项/界面表行/功能点明细表行」；复杂叙述保留为 seed，交由 skill 按原文继续细拆。
const fs = require('fs');
const path = require('path');
const { tableRows } = require('./lib');
const root = path.join(__dirname, '..', 'references', 'rule-baselines', 'hzmj');
const out = path.join(root, 'checkpoints');
fs.mkdirSync(out, { recursive: true });
const points = [];
function add(ruleId, file, section, sourceType, text, line, tier) {
  points.push({ ruleId, file, section, sourceType, text: text.trim(), line, tier, status: 'unverified', evidence: '' });
}
for (const file of fs.readdirSync(path.join(root, 'flow-handler')).filter(f => /^\d{2}-.*\.md$/.test(f)).sort()) {
  const fileNo = file.slice(0, 2); const lines = fs.readFileSync(path.join(root, 'flow-handler', file), 'utf8').split(/\r?\n/);
  let section = '未分类'; let index = 0;
  for (let lineNo = 0; lineNo < lines.length; lineNo += 1) {
    const line = lines[lineNo];
    if (/^#{1,4}\s+/.test(line)) section = line.replace(/^#+\s*/, '').trim();
    const bullet = line.match(/^\s*(?:[-*]|\d+\.)\s+(.+)$/);
    if (bullet) add(`R${fileNo}-${String(++index).padStart(3, '0')}`, `flow-handler/${file}`, section, 'implementation-reverse', bullet[1], lineNo + 1, 'deterministic');
  }
  // 界面类表格每行是一个独立验收点，跳过表头与分隔行
  const rows = tableRows(lines.join('\n'));
  for (const row of rows) {
    if (row.every(cell => /^-+$/.test(cell)) || ['界面区域', '顺序', '项目', '内容'].includes(row[0])) continue;
    if (row.filter(Boolean).length >= 2) add(`R${fileNo}-${String(++index).padStart(3, '0')}`, `flow-handler/${file}`, section, 'implementation-reverse', row.join('；'), 0, 'deterministic-table');
  }
}
const prd = fs.readFileSync(path.join(root, 'legacy-prd.md'), 'utf8').split(/\r?\n/);
let section = 'PRD'; let index = 0;
for (let i = 0; i < prd.length; i += 1) {
  const line = prd[i];
  if (/^#{1,4}\s+/.test(line)) section = line.replace(/^#+\s*/, '').trim();
  // 功能点表：稳定 ID 行优先保留原 ID
  const cells = line.match(/^\|\s*([A-Z][A-Z0-9-]*-\d+)\s*\|\s*(.*?)\s*\|/);
  if (cells) add(cells[1], 'legacy-prd.md', section, 'reference-prd', line.split('|').slice(1, -1).map(x => x.trim()).join('；'), i + 1, 'deterministic-feature-table');
  // 明确的编号规则作为待细拆种子，避免把整篇叙述静默遗漏
  const numbered = line.match(/^\s*\d+\.\s+(.+)$/);
  if (numbered) add(`RP-${String(++index).padStart(3, '0')}`, 'legacy-prd.md', section, 'reference-prd', numbered[1], i + 1, 'seed');
}
const meta = { baseline: 'hzmj', sourceVersion: 'rule-baselines hzmj copied 2026-12-03', generatedAt: new Date().toISOString(), count: points.length, points };
fs.writeFileSync(path.join(out, 'manifest.json'), JSON.stringify(meta, null, 2), 'utf8');
fs.writeFileSync(path.join(out, 'manifest.md'), `# 杭州麻将规则检查点种子\n\n- 数量：${points.length}\n- 说明：确定性种子来自 flow-handler 列表/表格和 legacy PRD 功能点表/编号条款；复杂叙述按 skill 规则继续细拆，不能静默跳过。\n`, 'utf8');
console.log(`已生成 hzmj 检查点种子 ${points.length} 条`);

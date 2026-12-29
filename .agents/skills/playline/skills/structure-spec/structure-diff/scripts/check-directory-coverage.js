// 变体目录分类覆盖检查：只检查变体 source/requirement 与 atoms / 目录分类，不读或修改基线库。
// 用法：node skills/structure-spec/structure-diff/scripts/check-directory-coverage.js <玩法名>
const fs = require('fs');
const path = require('path');

const ROOT = process.cwd();
const game = process.argv[2];
if (!game) throw new Error('缺少玩法目录名');
const workspace = process.cwd();
const { paths, ensureVariantSource } = require('./lib/xc-context');
const sourceDir = ensureVariantSource(workspace, game);
const sourceFile = ['requirement.md', 'requirement.txt'].map(file => path.join(sourceDir, file)).find(fs.existsSync);
if (!sourceFile) throw new Error('缺少 source/requirement.md 或 source/requirement.txt');
const diff = paths(workspace, game).diff;
const atomsFile = path.join(diff, 'atoms.md');
const classifyFile = path.join(diff, 'directory-classification.md');
const reportFile = path.join(diff, 'directory-coverage.md');
if (!fs.existsSync(atomsFile)) {
  throw new Error(`找不到 ${atomsFile}\n当前 cwd：${workspace}\n玩法参数：${game}\n请确认：（1）atoms.md 已由第 2 步写完（文件不存在就不要跑本脚本）；（2）玩法名参数与 game_name 完全一致；
（3）从工作区根调用，不要在 run 或其他子目录下执行。`);
}

const source = fs.readFileSync(sourceFile, 'utf8');
const lines = source.split(/\r?\n/);
function headings() {
  const marks = [];
  for (let index = 0; index < lines.length; index += 1) {
    const match = lines[index].match(/^(#{1,6})\s+(.+?)\s*$/);
    if (match) marks.push({ level: match[1].length, title: match[2], start: index + 1 });
  }
  if (!marks.length) return [{ path: '全文', start: 1, end: lines.length }];
  const stack = [];
  return marks.map((mark, index) => {
    while (stack.length && stack.at(-1).level >= mark.level) stack.pop();
    stack.push(mark);
    const pathParts = stack.map(item => item.title);
    const nextSameOrHigher = marks.slice(index + 1).find(item => item.level <= mark.level);
    const nextAny = marks[index + 1];
    return {
      path: pathParts.join(' > '),
      start: mark.start,
      end: (nextSameOrHigher?.start ?? lines.length + 1) - 1,
      // 父标题的范围会包含子标题；命中只算它自己的正文，避免父「元信息」误显示所有子章节 atom
      ownEnd: (nextAny?.start ?? lines.length + 1) - 1,
    };
  });
}
function atomRows() {
  const text = fs.readFileSync(atomsFile, 'utf8');
  return [...text.matchAll(/^\|\s*(A\d+)\s*\|\s*(.*?)\s*\|/gm)].map(match => ({ id: match[1], quote: match[2].replace(/〔.*?〕/g, '').trim() }));
}
// ponytail: 短于5字的原句（如玩法变体名）在多个章节子串误命中，不参与章节命中；出现真短句时改为按句边界匹配
const MIN_QUOTE_LEN = 5;
function classifications() {
  if (!fs.existsSync(classifyFile)) return new Map();
  const map = new Map();
  for (const line of fs.readFileSync(classifyFile, 'utf8').split(/\r?\n/)) {
    const cells = line.match(/^\|\s*(.*?)\s*\|\s*(.*?)\s*\|\s*(.*?)\s*\|\s*$/);
    if (!cells || ['章节', '---'].includes(cells[1])) continue;
    map.set(cells[1], { status: cells[2], evidence: cells[3] });
  }
  return map;
}
const allowed = new Set(['差异已拆', '基线继承', '范围外', '元信息', '待确认']);
// 原文沿用类表述：只有这种章节才能整章标基线继承
const BASELINE_REUSE = /沿用|交给通用|由通用|通用模块|通用托管|按通用|按基底|按基座|按基线处理/;
const atoms = atomRows();
const classes = classifications();
const chapters = headings();
const invalid = [];
const rows = chapters.map(chapter => {
  const content = lines.slice(chapter.start - 1, chapter.ownEnd).join('\n');
  const hits = atoms.filter(atom => atom.quote.length >= MIN_QUOTE_LEN && content.includes(atom.quote)).map(atom => atom.id);
  const entry = classes.get(chapter.path);
  let status = entry?.status || '';
  let evidence = entry?.evidence || '';
  if (hits.length && !status) { status = '差异已拆'; evidence = hits.join('、'); }
  if (!status) { status = '待确认'; evidence = '未分类'; }
  if (!allowed.has(status)) invalid.push(`${chapter.path}：状态「${status}」不在允许集合`);
  if (status === '差异已拆' && !hits.length && !/A\d+/.test(evidence)) invalid.push(`${chapter.path}：标为差异已拆但没有原子点命中`);
  if (status !== '差异已拆' && !evidence) invalid.push(`${chapter.path}：状态「${status}」缺少依据`);
  // 基线继承只能用原文的沿用表述；只写「与基线某卡一致」等于整章免拆，真实差异会被漏掉
  if (status === '基线继承' && !BASELINE_REUSE.test(evidence)) {
    invalid.push(`${chapter.path}：标为基线继承但依据没有原文沿用表述（只写基线卡 ID 不能免拆点，应拆点后在 check.md 判「与基线相同」）`);
  }
  return { ...chapter, hits, status, evidence };
});
for (const key of classes.keys()) if (!chapters.some(chapter => chapter.path === key)) invalid.push(`目录分类引用了不存在的章节：${key}`);
const pending = rows.filter(row => row.status === '待确认');
const linesOut = [
  '# 需求目录分类覆盖检查', '',
  `- 原文：\`${path.relative(workspace, sourceFile).replace(/\\/g, '/')}\``,
  `- 原子点：\`${path.relative(workspace, atomsFile).replace(/\\/g, '/')}\``,
  `- 分类：\`${path.relative(workspace, path.join(diff, 'directory-classification.md')).replace(/\\/g, '/')}\``,
  '- 规则：每个标题章节必须归类为 差异已拆 / 基线继承 / 范围外 / 元信息 / 待确认。此检查不要求每节都有差异 atom。', '',
  '## 汇总', '',
  `- 章节 ${rows.length} 个；差异已拆 ${rows.filter(row => row.status === '差异已拆').length} 个；基线继承 ${rows.filter(row => row.status === '基线继承').length} 个；范围外 ${rows.filter(row => row.status === '范围外').length} 个；元信息 ${rows.filter(row => row.status === '元信息').length} 个；待确认 ${pending.length} 个。`, '',
  '## 章节分类', '',
  '| 章节 | 行区间 | 原子点 | 状态 | 依据 |', '| --- | --- | --- | --- | --- |',
  ...rows.map(row => `| ${row.path} | ${row.start}-${row.end} | ${row.hits.join('、') || '无'} | ${row.status} | ${row.evidence.replace(/\|/g, '\\|')} |`), '',
  '## 分类错误', '', ...(invalid.length ? invalid.map(item => `- ${item}`) : ['无。']), '',
  '## 待确认章节', '', ...(pending.length ? pending.map(row => `- ${row.path}（第 ${row.start}-${row.end} 行）：${row.evidence}`) : ['无。']), '',
];
fs.mkdirSync(diff, { recursive: true });
fs.writeFileSync(reportFile, linesOut.join('\n'), 'utf8');
console.log(`目录分类：章节 ${rows.length}，待确认 ${pending.length}，分类错误 ${invalid.length}`);
console.log(`报告：${path.relative(workspace, reportFile)}`);
if (invalid.length) process.exitCode = 2;

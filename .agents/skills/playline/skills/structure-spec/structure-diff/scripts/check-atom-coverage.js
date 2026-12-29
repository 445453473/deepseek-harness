// 原文行级反向覆盖检查：核对「差异已拆」章节的每个内容行是否被 atoms.md 原句实质覆盖，
// 并筛查原子点原句的截断与改写嫌疑。只检查，不修改任何产物。
// 用法：node skills/structure-spec/structure-diff/scripts/check-atom-coverage.js <玩法名>
const fs = require('fs');
const path = require('path');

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
const reportFile = path.join(diff, 'atom-coverage.md');
if (!fs.existsSync(atomsFile)) {
  throw new Error(`找不到 ${atomsFile}\n当前 cwd：${workspace}\n玩法参数：${game}\n请确认：（1）atoms.md 已由第 2 步写完（文件不存在就不要跑本脚本）；（2）gameId 与玩法名参数正确；
（3）从工作区根调用，不要在 run 或其他子目录下执行。`);
}

const source = fs.readFileSync(sourceFile, 'utf8');
const lines = source.split(/\r?\n/);

// 归一化：只保留中文、字母、数字，抹平标点、空白、竖线、转义反斜杠等书写差异
function normalize(text) {
  return text.replace(/[^A-Za-z0-9\u4e00-\u9fff]/g, '');
}
// 剔除纯章节指引子句（「完整选项及生效条件见 2.3.2」类），它们不单独成原子点
function stripReferences(text) {
  return normalize(text).replace(/见\d{1,3}(?:\d{1,3})*/g, '');
}
// 3 字滑窗片段集合；返回 null 表示文本太短不成片段
function shingles(text) {
  const t = normalize(text);
  const set = new Set();
  for (let i = 0; i + 3 <= t.length; i += 1) set.add(t.slice(i, i + 3));
  return set.size ? set : null;
}
// target 的片段在 haystack 中命中的比例
function hitRatio(targetSet, haystackSet) {
  if (!targetSet) return 1;
  let hit = 0;
  let total = 0;
  for (const sh of targetSet) {
    total += 1;
    if (haystackSet.has(sh)) hit += 1;
  }
  return hit / total;
}

function headings() {
  const marks = [];
  for (let index = 0; index < lines.length; index += 1) {
    const match = lines[index].match(/^(#{1,6})\s+(.+?)\s*$/);
    if (match) marks.push({ level: match[1].length, title: match[2], start: index + 1 });
  }
  if (!marks.length) return [{ path: '全文', start: 1, end: lines.length, ownEnd: lines.length }];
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
      ownEnd: (nextAny?.start ?? lines.length + 1) - 1,
    };
  });
}
function atomRows() {
  const text = fs.readFileSync(atomsFile, 'utf8');
  return [...text.matchAll(/^\|\s*(A\d+)\s*\|\s*(.*?)\s*\|/gm)].map(match => ({
    id: match[1],
    quote: match[2].replace(/〔.*?〕/g, '').trim(),
  }));
}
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

// 表格分隔行（| --- | --- |）与表头行（其后紧跟分隔行的行）不要求覆盖
function isSeparator(line) {
  const bare = line.replace(/\s/g, '');
  return /^\|?:?-{1,}(:?\|:?-{1,})*:?\|?$/.test(bare) && bare.includes('-');
}
function isTableRow(line) {
  return line.trim().startsWith('|');
}

const atoms = atomRows();
if (!atoms.length) throw new Error('atoms.md 里没有解析到任何原子点行');
// 所有原子点原句的片段并集：一行原文可由多条原子点共同覆盖
const atomUnion = new Set();
for (const atom of atoms) for (const sh of shingles(atom.quote) ?? []) atomUnion.add(sh);
const classes = classifications();
const chapters = headings();

// 只核对「差异已拆」章节；基线继承、范围外、元信息、待确认章节由目录分类闸门负责
const checkedChapters = chapters.filter(chapter => classes.get(chapter.path)?.status === '差异已拆');
if (!checkedChapters.length) throw new Error('directory-classification.md 里没有「差异已拆」章节；请先完成第 2 步第 4 拍的分类并跑 check-directory-coverage.js');

const uncovered = [];
let checkedLines = 0;
for (const chapter of checkedChapters) {
  for (let index = chapter.start; index <= chapter.ownEnd; index += 1) {
    const line = lines[index - 1];
    if (!line || !line.trim()) continue;
    if (/^#{1,6}\s/.test(line)) continue; // 标题行
    if (isTableRow(line) && isSeparator(lines[index] ?? '')) continue; // 表头行
    if (isSeparator(line)) continue;
    const bare = stripReferences(line);
    if (bare.length < 8) continue; // 过短行（如「|21|全求人|」）不成语义片段，跳过
    checkedLines += 1;
    const set = shingles(bare);
    const ratio = hitRatio(set, atomUnion);
    if (ratio < 0.6) {
      let best = { id: '无', ratio: 0 };
      for (const atom of atoms) {
        const single = hitRatio(set, shingles(atom.quote) ?? new Set());
        if (single > best.ratio) best = { id: atom.id, ratio: single };
      }
      uncovered.push({
        line: index,
        chapter: chapter.path,
        excerpt: line.trim().replace(/\s+/g, ' ').slice(0, 60),
        bestId: best.id,
        ratio,
      });
    }
  }
}

// 原子点改写嫌疑：原句的分段（按 ；。切）在全文中的命中率过低，说明不是原文用词
const sourceAll = shingles(source);
const tampered = [];
for (const atom of atoms) {
  for (const segment of atom.quote.split(/[；。;]/)) {
    const segSet = shingles(segment);
    if (!segSet || normalize(segment).length < 10) continue;
    const ratio = hitRatio(segSet, sourceAll);
    if (ratio < 0.8) tampered.push({ id: atom.id, segment: segment.trim().slice(0, 60), ratio });
  }
}

// 合并句子嫌疑：一句一个原子点；原句里出现两个及以上句末标点说明把多句合成了一条
const merged = atoms
  .filter(atom => (atom.quote.match(/[。！？]/g) || []).length >= 2)
  .map(atom => ({ id: atom.id, quote: atom.quote.slice(0, 60) }));

const linesOut = [
  '# 原子点原文覆盖检查', '',
  `- 原文：\`${path.relative(workspace, sourceFile).replace(/\\/g, '/')}\``,
  `- 原子点：\`${path.relative(workspace, atomsFile).replace(/\\/g, '/')}\`（${atoms.length} 条）`,
  `- 口径：只核对「差异已拆」章节；基线继承、范围外、元信息、待确认章节由目录分类闸门负责。`,
  `- 判定：内容行归一化后按 3 字滑窗在原子点原句中命中率 ≥ 0.6 记为已覆盖；原句分段在全文命中率 < 0.8 记为改写嫌疑。`, '',
  '## 汇总', '',
  `- 核对内容行 ${checkedLines} 行（章节 ${checkedChapters.length} 个）；未覆盖 ${uncovered.length} 行；改写嫌疑 ${tampered.length} 条；合并句子的原子点 ${merged.length} 条。`, '',
  '## 未覆盖原文行（必须补原子点或转入 5-diff-ask-skill）', '',
  '| 原文行 | 章节 | 内容摘录 | 最佳单条命中 | 行覆盖率 |', '| --- | --- | --- | --- | --- |',
  ...uncovered.map(row => `| ${row.line} | ${row.chapter} | ${row.excerpt.replace(/\|/g, '\\|')} | ${row.bestId} | ${(row.ratio * 100).toFixed(0)}% |`), '',
  uncovered.length ? '' : '无。', '',
  '## 原句截断或改写嫌疑（违反「原句必须是原文内容」）', '',
  '| 原子点 | 片段摘录 | 全文命中率 |', '| --- | --- | --- |',
  ...tampered.map(row => `| ${row.id} | ${row.segment.replace(/\|/g, '\\|')} | ${(row.ratio * 100).toFixed(0)}% |`), '',
  tampered.length ? '' : '无。', '',
  '## 合并句子的原子点（违反「一句一个原子点」，必须拆开）', '',
  '| 原子点 | 原句摘录 |', '| --- | --- |',
  ...merged.map(row => `| ${row.id} | ${row.quote.replace(/\|/g, '\\|')} |`), '',
  merged.length ? '' : '无。', '',
];
fs.mkdirSync(diff, { recursive: true });
fs.writeFileSync(reportFile, linesOut.join('\n'), 'utf8');
console.log(`原子点覆盖：核对 ${checkedLines} 行，未覆盖 ${uncovered.length}，改写嫌疑 ${tampered.length}，合并句子 ${merged.length}`);
console.log(`报告：${path.relative(workspace, reportFile)}`);
if (uncovered.length || tampered.length || merged.length) process.exitCode = 2;

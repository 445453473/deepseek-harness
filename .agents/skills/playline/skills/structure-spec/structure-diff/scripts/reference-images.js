// 参考图解析：从 run/<gameId>/spec-structure/source/requirement.md 抽出本地图片引用，按「表格行 / 正文行」归组成
// run/<gameId>/spec-structure/diff/reference-images.json（机器读）与 reference-images.md（人读）。
// 只做确定性文本解析：不解码图片内容、不猜画面。
// 用法：node skills/structure-spec/structure-diff/scripts/reference-images.js <玩法名>
const fs = require('fs');
const path = require('path');

function parseImageTarget(raw) {
  const value = String(raw || '').trim().replace(/^<|>$/g, '');
  if (!value) return null;
  if (/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(value)) return null; // http/https/data 等外部协议不关联
  if (value.startsWith('/') || value.startsWith('//')) return null; // 绝对路径不关联
  let decoded = value;
  try { decoded = decodeURIComponent(value); } catch { /* 保留原串 */ }
  const segments = decoded.replaceAll('\\', '/').split('/').filter(s => s && s !== '.');
  if (!segments.length || segments.some(segment => segment === '..')) return null;
  return `source/${segments.map(s => s.normalize('NFC')).join('/')}`;
}

// 抽一行里的全部本地图片引用（Markdown ![]() 与 HTML <img src>）
function imagesOnLine(line) {
  const found = [];
  for (const match of line.matchAll(/!\[[^\]]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)/g)) {
    const target = parseImageTarget(match[1]);
    if (target && !found.includes(target)) found.push(target);
  }
  for (const match of line.matchAll(/<img[^>]*\bsrc=["']([^"']+)["']/gi)) {
    const target = parseImageTarget(match[1]);
    if (target && !found.includes(target)) found.push(target);
  }
  return found;
}

// 表格行去掉图片语法后的文字摘录：给人看「这张图挂在哪条需求旁边」
function plainText(line) {
  return line
    .replace(/!\[[^\]]*\]\([^)]*\)/g, '')
    .replace(/<img[^>]*>/gi, '')
    .replace(/[|\s]+/g, ' ')
    .trim()
    .slice(0, 120);
}

function collect(sourceText, sourceDir) {
  const lines = sourceText.split(/\r?\n/);
  const rows = [];
  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index];
    if (!line || !line.includes('<img') && !line.includes('![')) continue;
    const images = imagesOnLine(line).map(target => ({
      path: target,
      raw: target.replace(/^source\//, ''),
      exists: fs.existsSync(path.join(sourceDir, ...target.replace(/^source\//, '').split('/'))),
    })).filter(item => item.path);
    if (!images.length) continue;
    rows.push({
      line: index + 1,
      inTable: line.trim().startsWith('|'),
      text: plainText(line),
      images,
    });
  }
  return rows;
}

const game = process.argv[2];
if (!game) throw new Error('缺少玩法目录名');
const workspace = process.cwd();
const { paths, ensureVariantSource } = require('./lib/xc-context');
const sourceDir = ensureVariantSource(workspace, game);
const sourceFile = ['requirement.md', 'requirement.txt'].map(file => path.join(sourceDir, file)).find(fs.existsSync);
if (!sourceFile) throw new Error(`缺少 ${path.join(sourceDir, 'requirement.md')} 或 requirement.txt`);
const diff = paths(workspace, game).diff;
if (!fs.existsSync(diff)) throw new Error(`找不到 ${path.relative(workspace, diff)}，请先完成第 1 步基线确认后再跑本脚本。`);

const rows = collect(fs.readFileSync(sourceFile, 'utf8'), sourceDir);
const tableRows = rows.filter(row => row.inTable);
const inlineImages = rows.filter(row => !row.inTable);
const flat = rows.flatMap(row => row.images.map(image => ({ ...image, line: row.line, inTable: row.inTable, text: row.text })));
const missing = flat.filter(image => !image.exists);

const jsonFile = path.join(diff, 'reference-images.json');
const mdFile = path.join(diff, 'reference-images.md');
fs.writeFileSync(jsonFile, JSON.stringify({ source: path.relative(workspace, sourceFile).replace(/\\/g, '/'), tableRows, inlineImages, images: flat }, null, 2), 'utf8');

const md = [
  '# 参考图解析', '',
  `- 原文：\`${path.relative(workspace, sourceFile).replace(/\\/g, '/')}\``,
  `- 图片引用：${flat.length} 处（表格行内 ${tableRows.length} 行，正文 ${inlineImages.length} 行）；缺失 ${missing.length} 张。`,
  '- 用法：表格同一行的图片与该行规则文字属于同一需求上下文（即使分在不同单元格）。',
  '  拆原子点时，把该行图片写进原子点原句尾部：`〔参考图：source/<原相对路径>〕`（检查脚本会剥掉这个尾注）。',
  '  写 V 卡时在标准槽位（最后一个槽是「保持到」）之后逐行写 `- **参考图**：source/<原相对路径>`；',
  '  图片不存在时仍保留该行，并补一行 `- **参考图状态**：缺少参考图`。不要把图片挂到非 V 卡。', '',
  '## 表格行参考图', '',
  '| 原文行 | 相邻需求文字 | 参考图 | 文件状态 |', '| --- | --- | --- | --- |',
  ...tableRows.flatMap(row => row.images.map(image =>
    `| ${row.line} | ${row.text.replace(/\|/g, '\\|')} | \`${image.path}\` | ${image.exists ? '存在' : '缺少参考图'} |`)),
  '', tableRows.length ? '' : '无。', '',
  '## 正文参考图', '',
  '| 原文行 | 相邻需求文字 | 参考图 | 文件状态 |', '| --- | --- | --- | --- |',
  ...inlineImages.flatMap(row => row.images.map(image =>
    `| ${row.line} | ${row.text.replace(/\|/g, '\\|')} | \`${image.path}\` | ${image.exists ? '存在' : '缺少参考图'} |`)),
  '', inlineImages.length ? '' : '无。', '',
];
fs.writeFileSync(mdFile, md.join('\n'), 'utf8');

console.log(`参考图：${flat.length} 处引用（表格行 ${tableRows.length} 行，正文 ${inlineImages.length} 行），缺失 ${missing.length} 张`);
console.log(`产物：${path.relative(workspace, jsonFile)}、${path.relative(workspace, mdFile)}`);

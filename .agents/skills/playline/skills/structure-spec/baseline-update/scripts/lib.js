const fs = require('fs');
const path = require('path');

const ROOT = process.cwd();
const SKILL_ROOT = path.resolve(__dirname, '../../../../');
function contentSpecsRoot() {
  if (process.env.XC_KNOWLEDGE_ROOT) return path.resolve(process.env.XC_KNOWLEDGE_ROOT);
  const workspace = process.env.PLAYLINE_WORKSPACE || process.env.XC_WORKSPACE || ROOT;
  const infoPath = path.join(workspace, 'req', 'xc_spce_info.json');
  const info = JSON.parse(fs.readFileSync(infoPath, 'utf8'));
  const profile = String(info.project_profile || '').trim();
  if (!profile) throw new Error('req/xc_spce_info.json 缺少 project_profile');
  return path.join(workspace, 'packs', profile, 'specs');
}
const KNOWLEDGE = contentSpecsRoot();
const CARD_ID = /^[A-Z]-[A-Z0-9]+-\d{2}$/;
const CONFIG_ID = /^C-[A-Z][A-Z0-9]*-\d{2}$/;

function read(file) { return fs.readFileSync(file, 'utf8'); }
function tableRows(markdown) {
  return markdown.split(/\r?\n/).filter(line => /^\|/.test(line))
    .map(line => line.split('|').slice(1, -1).map(cell => cell.trim()));
}
function slotsFromRules() {
  const rules = read(path.join(SKILL_ROOT, 'skills', 'structure-spec', 'structure-diff', 'references', 'rules.md'));
  const out = {};
  for (const row of tableRows(rules)) if (row.length >= 3 && /^`[A-Z]-`$/.test(row[1])) out[row[1][1]] = row[2].split('、');
  return out;
}
function parseLibrary(dir) {
  if (!fs.existsSync(dir)) throw new Error(`基线目录不存在：${path.relative(ROOT, dir)}`);
  const indexPath = path.join(dir, 'index.md');
  if (!fs.existsSync(indexPath)) throw new Error(`缺少 index.md：${path.relative(ROOT, dir)}`);
  const index = read(indexPath);
  const declared = [...index.matchAll(/`(ST-\d+-[^`]+\.md)`/g)].map(match => match[1]);
  const stages = [];
  for (const file of fs.readdirSync(dir).filter(file => /^ST-\d+.*\.md$/.test(file)).sort()) {
    const lines = read(path.join(dir, file)).split(/\r?\n/);
    const stage = { code: file.match(/^(ST-\d+)/)[1], file, head: lines[0] || '', config: null, cards: [] };
    let card = null;
    for (const line of lines.slice(1)) {
      if (/^####\s/.test(line)) {
        const match = line.match(/^####\s+(\S+)\s+(.*)$/);
        card = { id: match[1], name: match[2], slots: [], stage: stage.code };
        stage.cards.push(card);
      } else if (/^\|/.test(line)) {
        if (!stage.config) stage.config = [];
        stage.config.push(line.split('|').slice(1, -1).map(cell => cell.trim()));
      } else {
        const match = line.match(/^-\s+\*\*([^*]+)\*\*：(.*)$/);
        if (match && card) card.slots.push({ key: match[1].trim(), value: match[2].trim() });
      }
    }
    stages.push(stage);
  }
  // 父基线：元数据「父基线」优先；旧「目录」写法不能指向自己（回同步的玩法文档基线就是本库，否则成自环）
  const own = path.basename(dir);
  const explicitParent = (index.match(/^[-*]\s*(?:\*\*)?父基线(?:\*\*)?\s*[：:]\s*`?knowledge\/([^/`]+)\/?`?/m) || [])[1] || '';
  const legacyParent = (index.match(/^[-*]\s*目录：`([^`]+)`/m) || [])[1] || '';
  const legacyName = legacyParent.replace(/^knowledge\//, '').replace(/\/$/, '');
  const base = explicitParent ? `knowledge/${explicitParent}/` : (legacyName && legacyName !== own ? legacyParent : '');
  return { dir, index, base, declared, stages };
}
function loadChain(name) {
  const chain = [];
  let current = path.join(KNOWLEDGE, name);
  for (let depth = 0; depth < 8; depth += 1) {
    const lib = parseLibrary(current);
    chain.unshift(lib);
    if (!lib.base) return chain;
    current = path.join(KNOWLEDGE, String(lib.base).replace(/^knowledge\//, '').replace(/\/$/, ''));
  }
  throw new Error('基线链超过 8 层或存在循环引用');
}
function configs(stages) {
  const out = [];
  for (const stage of stages) {
    if (!stage.config || stage.config.length < 3) continue;
    const head = stage.config[0];
    const id = head.indexOf('ID'); const item = head.indexOf('项');
    if (id < 0 || item < 0) continue;
    for (const row of stage.config.slice(2)) if (row[id] || row[item]) out.push({ id: (row[id] || '').replace(/`/g, ''), item: row[item] || '', stage: stage.code });
  }
  return out;
}
function contracts(file) {
  return tableRows(read(path.join(__dirname, '..', 'references', file))).slice(2);
}
function outputDir(name) { return path.join(ROOT, 'run', 'baseline-health', name); }

module.exports = { ROOT, KNOWLEDGE, CARD_ID, CONFIG_ID, read, tableRows, slotsFromRules, loadChain, configs, contracts, outputDir };

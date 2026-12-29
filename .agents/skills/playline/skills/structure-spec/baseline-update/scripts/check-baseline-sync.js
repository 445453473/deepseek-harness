// 基座变更自动同步（R7 P4）：检查基座型差异库 B 相对其父基线 A 的同步状态，能自动同步的直接改元数据。
//
// 用法：
//   node check-baseline-sync.js [--dry-run] [--json]
//     --dry-run  只报告不写文件
//     --json     只输出 JSON
//
// 自动同步的边界（这条线不能越）：
//   ✅ 自动：刷新 B 的「父基线指纹」「同步状态」——纯元数据，不改任何规则正文
//   ✅ 自动继承：A 新增的卡/配置，B 没覆盖就天然继承（差异库语义，不需要写进 B）
//   ❌ 不自动：A 修改/删除了 B 正在覆盖的卡 → 冲突，只报告，等人工决定
//   ❌ 不自动：改写 B 的差异卡正文——那是业务决定，自动化会把「技术同步」伪装成「业务确认」
//
// 为什么可以自动刷指纹：指纹只是「B 是基于哪一版 A 建的」这一事实的记录。A 新增了 B 没覆盖的卡时，
// B 语义上已经继承到了（差异库不写即继承），所以刷指纹是如实记录，不是掩盖差异。
const fs = require('fs');
const path = require('path');

const HERE = __dirname;
const ROOT = process.cwd();
const SKILL_ROOT = path.resolve(HERE, '../../../..');
function contentSpecsRoot() {
  if (process.env.XC_KNOWLEDGE_ROOT) return path.resolve(process.env.XC_KNOWLEDGE_ROOT);
  const workspace = process.env.PLAYLINE_WORKSPACE || process.env.XC_WORKSPACE || process.cwd();
  const infoPath = path.join(workspace, 'req', 'xc_spce_info.json');
  const info = JSON.parse(require('fs').readFileSync(infoPath, 'utf8'));
  const profile = String(info.project_profile || '').trim();
  if (!profile) throw new Error('req/xc_spce_info.json 缺少 project_profile');
  return path.join(workspace, 'packs', profile, 'specs');
}
const KNOWLEDGE = contentSpecsRoot();
const META_HEADING = /^##\s*基线元数据\s*$/m;

const args = process.argv.slice(2);
const dryRun = args.includes('--dry-run');
const jsonMode = args.includes('--json');

const log = msg => { if (!jsonMode) console.log(msg); };

// ── 库解析（与 scripts/spec-structure/baseline-chain-tool/baseline-chain-lib.mjs 保持同一套语义）──

const readIndex = name => {
  const file = path.join(KNOWLEDGE, name, 'index.md');
  return fs.existsSync(file) ? fs.readFileSync(file, 'utf8') : null;
};

const stFiles = name => {
  const dir = path.join(KNOWLEDGE, name);
  return fs.existsSync(dir) ? fs.readdirSync(dir).filter(f => /^ST-\d+.*\.md$/.test(f)).sort() : [];
};

// 内容指纹：index.md 正文（剔除元数据区，否则写元数据会让自己的指纹漂移）+ 所有 ST 文件
// 剔除 FGUI 内联块（任务 workspace 副本会带，不能算进共享基座指纹）
function fingerprint(name) {
  const text = readIndex(name);
  if (text === null) return null;
  const crypto = require('crypto');
  const hash = crypto.createHash('sha256');
  hash.update(text.replace(/\r\n/g, '\n').replace(META_HEADING.source ? /^##\s*基线元数据\s*$[\s\S]*?(?=^##\s|$(?![\s\S]))/m : /$^/, '').trimEnd());
  for (const file of stFiles(name)) {
    const body = fs.readFileSync(path.join(KNOWLEDGE, name, file), 'utf8')
      .replace(/\r\n/g, '\n')
      .replace(/^\*\*FGUI交付\*\*[^\n]*(?:\n(?!####\s|##\s)[^\n]*)*/gm, '')
      .replace(/\n{3,}/g, '\n\n')
      .trimEnd();
    hash.update(`\n${file}\n`).update(body);
  }
  return `sha256:${hash.digest('hex').slice(0, 16)}`;
}

// 读库的元数据块
function metaOf(name) {
  const text = readIndex(name);
  if (text === null) return null;
  const m = text.match(/^##\s*基线元数据\s*$([\s\S]*?)(?=^##\s|$(?![\s\S]))/m);
  const block = m ? m[1] : '';
  const field = key => (block.match(new RegExp(`^-\\s*${key}\\s*[：:]\\s*(.*)$`, 'm')) || [])[1]?.trim() || '';
  // 父基线兼容旧格式「- 目录：knowledge/X/」
  const parent = field('父基线').replace(/^`?knowledge\//, '').replace(/\/`?$/, '')
    || (text.match(/^-\s*目录：\s*`?knowledge\/([^/`]+)\/?`?/m) || [])[1] || '';
  return {
    type: field('库类型'),
    parent,
    parentFingerprint: field('父基线指纹'),
    status: field('同步状态'),
    raw: block,
  };
}

// 卡 ID → 差异槽（修改/新增/…）。用于区分两种「B 有 A 没有」：
//   差异=新增 的卡：差异库的正常形态，父基线本来就没有，不算冲突
//   差异=修改 的卡：B 声称在改父基线的某张卡，父基线却没了 → 才是冲突
function cardMap(name) {
  const map = new Map();
  const body = text => text.replace(/^\*\*FGUI交付\*\*[^\n]*(?:\n(?!####\s|##\s)[^\n]*)*/gm, '');
  for (const file of stFiles(name)) {
    const text = body(fs.readFileSync(path.join(KNOWLEDGE, name, file), 'utf8'));
    for (const block of text.split(/^####\s/m).slice(1)) {
      const id = (block.match(/^(\S+)/) || [])[1] || '';
      const diff = (block.match(/^-\s+\*\*差异\*\*：\s*(.*)$/m) || [])[1]?.trim() || '';
      if (id) map.set(id, diff);
    }
  }
  return map;
}

const isBaseLibrary = name => name.includes('基座');

// 可同步的库：目录名含「基座」且有父基线（基座型差异库）
function diffBases() {
  if (!fs.existsSync(KNOWLEDGE)) return [];
  return fs.readdirSync(KNOWLEDGE, { withFileTypes: true })
    .filter(entry => entry.isDirectory() && isBaseLibrary(entry.name))
    .map(entry => entry.name)
    .filter(name => {
      const meta = metaOf(name);
      return meta && meta.parent && meta.parent !== name;
    })
    .sort();
}

// ── 写回元数据 ──

function writeMeta(name, { parentFingerprint, status }) {
  const file = path.join(KNOWLEDGE, name, 'index.md');
  const text = fs.readFileSync(file, 'utf8');
  const m = text.match(/^##\s*基线元数据\s*$([\s\S]*?)(?=^##\s|$(?![\s\S]))/m);
  if (!m) return false;
  let block = m[1];
  const setField = (key, value) => {
    const re = new RegExp(`^(-\\s*${key}\\s*[：:]\\s*).*$`, 'm');
    if (re.test(block)) block = block.replace(re, `$1${value}`);
    else block = `${block.replace(/\n*$/, '')}\n- ${key}：${value}\n`;
  };
  if (parentFingerprint) setField('父基线指纹', parentFingerprint);
  if (status) setField('同步状态', status);
  const next = text.slice(0, m.index) + `## 基线元数据${block}` + text.slice(m.index + m[0].length);
  fs.writeFileSync(file, next, 'utf8');
  return true;
}

// ── 主流程 ──

function checkOne(name) {
  const meta = metaOf(name);
  const parent = meta.parent;
  if (!readIndex(parent)) {
    return { library: name, parent, kind: 'missing-parent', message: `父基线 knowledge/${parent}/ 不存在或缺少 index.md`, syncable: false };
  }
  const current = fingerprint(parent);
  if (!meta.parentFingerprint) {
    return {
      library: name, parent, kind: 'no-fingerprint', current,
      message: '元数据里没有「父基线指纹」，无法判断是否落后于父基线',
      syncable: true, nextStatus: '已同步',
    };
  }
  if (meta.parentFingerprint === current) {
    return { library: name, parent, kind: 'same', current, message: '已是最新', syncable: false };
  }

  // 父基线变了：判断 B 声称「修改」的卡在父基线里还在不在——不在就是冲突
  const parentCards = cardMap(parent);
  const ownCards = cardMap(name);
  // 只有 B 标「修改」的卡才是「依赖父基线存在」的；标「新增」的卡是 B 特有，父基线没有属正常
  const orphaned = [...ownCards.entries()]
    .filter(([id, diff]) => diff === '修改' && !parentCards.has(id))
    .map(([id]) => id);
  if (orphaned.length) {
    return {
      library: name, parent, kind: 'conflict', current,
      message: `B 标「修改」的 ${orphaned.length} 张卡在父基线已不存在：${orphaned.slice(0, 5).join('、')}${orphaned.length > 5 ? ' …' : ''}`,
      conflicts: orphaned,
      syncable: false,
    };
  }
  // 父基线有、B 没写的卡：差异库不写即继承，不需要改 B 正文 → 可自动同步。
  // 注意这不是「本次新增」，而是「B 一直靠继承拿到的卡总数」，措辞不能说成新增。
  const inherited = [...parentCards.keys()].filter(id => !ownCards.has(id));
  return {
    library: name, parent, kind: 'outdated', current,
    message: `父基线已更新（${meta.parentFingerprint} → ${current}）；B 未覆盖的 ${inherited.length} 张父基线卡按差异库语义自动继承，无需改 B 正文`,
    inherited: inherited.length,
    syncable: true, nextStatus: '已同步',
  };
}

try {
  const names = diffBases();
  const results = names.map(checkOne);

  // 自动同步：只处理 syncable 的（刷指纹 + 状态），冲突一律留给人工
  const synced = [];
  for (const item of results) {
    if (!item.syncable) continue;
    if (!dryRun) writeMeta(item.library, { parentFingerprint: item.current, status: item.nextStatus || '已同步' });
    synced.push(item.library);
  }

  // 报告落盘：与 baseline-health 其它产物同目录，便于一起查看
  const reportDir = path.join(ROOT, 'run', 'baseline-health', 'sync');
  const reportFile = path.join(reportDir, 'sync-report.md');
  if (!dryRun && results.length) {
    const lines = [
      '# 基座同步报告', '',
      `- 检查时间：${new Date().toISOString()}`,
      `- 检查范围：${results.length} 个基座型差异库（目录名含「基座」且有父基线声明）`, '',
      '| 库 | 父基线 | 判定 | 说明 |', '| --- | --- | --- | --- |',
      ...results.map(item => `| ${item.library} | ${item.parent} | ${item.kind} | ${item.message} |`), '',
    ];
    if (synced.length) {
      lines.push(`## 已自动同步（${synced.length}）`, '', '只刷新了「父基线指纹」与「同步状态」，未改任何规则正文。', '');
      for (const name of synced) lines.push(`- ${name}`);
      lines.push('');
    }
    const conflict = results.filter(item => item.kind === 'conflict' || item.kind === 'missing-parent');
    lines.push(`## 需人工处理（${conflict.length}）`, '');
    if (!conflict.length) lines.push('无。');
    else for (const item of conflict) lines.push(`- **${item.library}**：${item.message}`, '  - 处理：确认 B 覆盖的卡在父基线新版本下是否仍成立；不再成立就在 B 里改卡或删卡，然后重跑本脚本。');
    lines.push('');
    fs.mkdirSync(reportDir, { recursive: true });
    fs.writeFileSync(reportFile, lines.join(String.fromCharCode(10)), 'utf8');
  }

  const counts = results.reduce((acc, item) => { acc[item.kind] = (acc[item.kind] || 0) + 1; return acc; }, {});
  if (jsonMode) {
    console.log(JSON.stringify({ dryRun, checked: results.length, counts, synced, results }, null, 2));
  } else {
    log(`基座同步检查：${results.length} 个基座型差异库${dryRun ? '（dry-run，未写文件）' : ''}`);
    for (const item of results) {
      const mark = { same: '=', outdated: '↑', conflict: '!', 'missing-parent': '×', 'no-fingerprint': '?' }[item.kind] || '?';
      log(`  ${mark} ${item.library}（父：${item.parent}）${item.message}`);
    }
    if (synced.length) log(`\n${dryRun ? '将自动同步' : '已自动同步'} ${synced.length} 个：${synced.join('、')}（只刷新父基线指纹与同步状态，未改任何规则正文）`);
    const conflicts = results.filter(item => item.kind === 'conflict' || item.kind === 'missing-parent');
    if (conflicts.length) {
      log(`\n需人工处理 ${conflicts.length} 个：`);
      for (const item of conflicts) log(`  - ${item.library}：${item.message}`);
      log('  处理方式：确认 B 覆盖的卡在父基线新版本下是否仍成立；不再成立就在 B 里改卡或删卡，然后重跑本脚本。');
    }
    if (!results.length) log('没有基座型差异库（目录名含「基座」且有父基线声明的库）。');
    else if (!dryRun) log(`
报告：${path.relative(ROOT, reportFile).split(path.sep).join('/')}`);
  }
  // 有冲突时返回非 0，便于 CI / 定时任务发现
  process.exitCode = results.some(item => item.kind === 'conflict' || item.kind === 'missing-parent') ? 1 : 0;
} catch (error) {
  if (jsonMode) { console.log(JSON.stringify({ ok: false, error: error.message })); process.exit(2); }
  throw error;
}

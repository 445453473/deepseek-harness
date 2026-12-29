// 范围外剔除器（R4 方案 B）：从本次玩法的 ST 产物里**直接删除**范围外卡片，并写剔除记录。
//
// 为什么直接在 ST 上删（方案 B）：
//   ST 是 Agent 写出来的产物，下游（preview / FGUI 需求提取 / 落位 / 美术）全部读它。
//   在 ST 上删干净，下游自然全部干净，不需要每个环节各写一遍过滤逻辑。
//   代价：不归档原文，取消范围外后需要重跑写卡阶段才能把卡写回来。
//
// 匹配语义：**按功能范围（关键词）**，不按卡片 ID。
//   卡 ID 会变（跨库同名、Agent 重写换 ID），按 ID 排除必然漏；
//   所以读 out-of-scope.json 的 rules[]，任何卡的卡名或槽位内容命中关键词就剔除。
//   旧格式「库|卡ID」仍兼容，作为精确兜底。
//
// 用法：node scripts/spec-structure/baseline-chain-tool/strip-out-of-scope.mjs <玩法目录名> [--json]
//   环境变量 XC_WORKSPACE（工作区根）由后端传入；本机手工跑默认仓库根
//   产物：
//     knowledge/<玩法>/ST-*.md                删除范围外卡片后的文件
//     run/<gameId>/spec-structure/diff/out-of-scope-removed.md  剔除记录（含未生效/已失效条目）
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadScope, matchCard } from './out-of-scope-match.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WORKSPACE = path.resolve(process.env.XC_WORKSPACE || process.cwd());
const game = process.argv[2];
if (!game) throw new Error('缺少玩法目录名参数');
const json = process.argv.includes('--json');

const GAME_ID = (() => {
  if (process.env.XC_GAME_ID && process.env.XC_GAME_ID.trim()) return process.env.XC_GAME_ID.trim();
  try {
    const settings = JSON.parse(fs.readFileSync(path.join(WORKSPACE, 'req', 'xc_spce_info.json'), 'utf8'));
    if (settings.game_id) return String(settings.game_id).trim();
  } catch { /* 无身份文件时后面报错 */ }
  return '';
})();
if (!GAME_ID) throw new Error('无法确定 game_id：请准备 req/xc_spce_info.json');
const KNOWN = path.join(WORKSPACE, 'run', GAME_ID, 'spec-structure', 'ST');
const SKILL_ROOT = path.resolve(__dirname, '../../..');
const KNOWLEDGE_ROOT = process.env.XC_KNOWLEDGE_ROOT
  ? path.resolve(process.env.XC_KNOWLEDGE_ROOT)
  : (() => {
      const info = JSON.parse(fs.readFileSync(path.join(WORKSPACE, 'req', 'xc_spce_info.json'), 'utf8'));
      const profile = String(info.project_profile || '').trim();
      if (!profile) throw new Error('req/xc_spce_info.json 缺少 project_profile');
      return path.join(WORKSPACE, 'packs', profile, 'specs');
    })();
const DIFF = path.join(WORKSPACE, 'run', GAME_ID, 'spec-structure', 'diff');

const readJson = file => { try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch { return null; } };

// 范围外规则（关键词范围 + 旧格式精确条目），任务快照优先
const scope = loadScope({ workspace: WORKSPACE, knowledgeRoot: KNOWLEDGE_ROOT });

// 本次基线链：只有链上的库，其范围外条目才与本次任务相关
function readChain() {
  const effective = readJson(path.join(DIFF, 'effective-baseline.json'));
  if (effective?.chain?.length) return effective.chain;
  // 回退：baseline.md 的链区块
  try {
    const text = fs.readFileSync(path.join(DIFF, 'baseline.md'), 'utf8');
    const block = text.match(/<!-- XC_BASELINE_CHAIN_START -->[\s\S]*?<!-- XC_BASELINE_CHAIN_END -->/);
    const line = block?.[0].match(/基线链（根→叶）：(.+)/);
    if (line) return line[1].split('→').map(s => s.trim().replace(/^`?knowledge\//, '').replace(/\/`?$/, '')).filter(Boolean);
    const single = text.match(/^[-*]\s*(?:\*\*)?\s*(?:推荐目录|推荐基线|基线目录)\s*(?:\*\*)?\s*[：:]\s*[`'"「]?\s*knowledge\/([^/`'"」\s|]+)\/?/m);
    return single ? [single[1]] : [];
  } catch { return []; }
}

// 解析一张卡的槽位（- **槽名**：内容），用于关键词匹配
function cardSlots(lines) {
  const slots = {};
  for (const line of lines) {
    const m = line.match(/^-\s+\*\*([^*]+)\*\*：(.*)$/);
    if (m) slots[m[1].trim()] = m[2].trim();
  }
  return slots;
}

// 从一份 ST 文本里删掉**命中范围外**的卡片（按卡名/槽位关键词，不按 ID）。
// 卡从 `#### <ID> 名称` 开始，到下一个 #### / ## 标题或文末结束
function stripCards(text, isOutOfScope, stageName = '') {
  const removed = [];
  const kept = [];
  const lines = text.split(/\r?\n/);
  let current = null;           // 正在收集的卡 { id, lines }
  let pending = [];             // 卡之前的其他内容（标题、配置表等）
  const flushPending = () => { kept.push(...pending); pending = []; };
  const flushCard = () => {
    if (!current) return;
    const name = (current.lines[0].match(/^####\s+\S+\s+(.*)$/) || [])[1] || '';
    const match = isOutOfScope({ id: current.id, name, slots: cardSlots(current.lines), stageName });
    if (match) removed.push({ id: current.id, name, text: current.lines.join('\n'), match });
    else kept.push(...current.lines);
    current = null;
  };
  for (const line of lines) {
    if (/^####\s/.test(line)) {
      flushCard();
      flushPending();
      const id = (line.match(/^####\s+(\S+)/) || [])[1] || '';
      current = { id, lines: [line] };
      continue;
    }
    // ## 级标题结束当前卡
    if (/^##\s/.test(line)) {
      flushCard();
      flushPending();
      kept.push(line);
      continue;
    }
    if (current) current.lines.push(line);
    else pending.push(line);
  }
  flushCard();
  flushPending();
  return { text: kept.join('\n'), removed };
}

function toMarkdown(report) {
  const out = ['# 范围外剔除记录', '',
    `- 生成时间：${report.generatedAt}`,
    `- 本次玩法：${report.game}`,
    `- 基线链：${report.chain.length ? report.chain.map(n => `knowledge/${n}/`).join(' → ') : '（未识别）'}`,
    `- 范围外清单：${report.scopeFile || '（没有清单文件）'}`, ''];
  out.push(`## 从 ST 产物中剔除的卡片（${report.removed.length} 张）`, '');
  if (!report.removed.length) out.push('本次没有从 ST 中删除任何卡片。', '');
  for (const item of report.removed) {
    out.push(`### ${item.cardId} ${item.name}`,
      `- 命中依据：${item.why || '（无）'}${item.ruleName ? `　范围规则「${item.ruleName}」` : ''}`,
      `- 阶段：${item.stage}`,
      `- 范围外原因：${item.reason || '（未填原因）'}`,
      item.markedAt ? `- 标记时间：${String(item.markedAt).slice(0, 16).replace('T', ' ')}` : null,
      `- 拦截层级：② ST 产物（已从 knowledge/${report.game}/${item.file} 删除）`, '');
  }
  out.push(`## 索引已拦截、ST 中本来就没有的（${report.preblocked.length} 张）`, '');
  if (!report.preblocked.length) out.push('无。', '');
  for (const item of report.preblocked) out.push(`- ${item.cardId} ${item.name}（${item.stage} · knowledge/${item.library}/）：${item.reason || '（未填原因）'}`);
  out.push('', `## 本次未生效的范围外条目（${report.inactive.length} 条）`, '');
  if (!report.inactive.length) out.push('无。', '');
  for (const item of report.inactive) out.push(`- ${item.cardId}（knowledge/${item.library}/）：${item.note}`);
  out.push('', `## 已失效的范围外条目（${report.stale.length} 条）`, '');
  if (!report.stale.length) out.push('无。', '');
  for (const item of report.stale) out.push(`- ${item.cardId}（knowledge/${item.library}/）：卡片已不存在（可能被改名或删除）`);
  out.push('');
  return out.filter(line => line !== null).join('\n');
}

try {
  const chain = readChain();
  // 判定「卡是否还存在」要查原始库文件，不能查索引：索引里的范围外卡已被剔除，
  // 用索引判断会把「拦截生效」误判成「卡片已失效」。
  const libCardIds = library => {
    for (const dir of [path.join(WORKSPACE, 'knowledge', library), path.join(KNOWLEDGE_ROOT, library)]) {
      if (!fs.existsSync(dir)) continue;
      const ids = new Set();
      for (const file of fs.readdirSync(dir).filter(f => /^ST-\d+.*\.md$/.test(f))) {
        const text = fs.readFileSync(path.join(dir, file), 'utf8');
        for (const m of text.matchAll(/^####\s+(\S+)/gm)) ids.add(m[1]);
      }
      if (ids.size) return ids;
    }
    return null;   // 找不到库内容，无法判定，按存在处理
  };

  // 剔除判定：走共享匹配库（卡名/槽位命中关键词即命中），旧格式精确条目作为兜底
  const isOutOfScope = card => {
    // 旧格式条目限定库：卡在本次玩法库下，无法判断它继承自哪个库，
    // 所以只要该条目所属库在本次基线链上就参与匹配（宁可多剔，由记录留痕）
    const scoped = {
      rules: scope.rules,
      cards: scope.cards.filter(item => chain.includes(item.library)),
    };
    return matchCard(card, scoped);
  };

  const removed = [];
  const preblocked = [];
  const stale = [];
  const inactive = [];
  let touchedFiles = 0;

  // 规则自身的作用面：关键词在本次基线链的库里命中多少张（用于「未生效」判定与记录）
  const chainCardCount = new Map();   // library -> 卡数
  for (const library of chain) {
    const ids = libCardIds(library);
    chainCardCount.set(library, ids ? ids.size : 0);
  }
  // 「未生效」只对旧格式精确条目报（规则是否命中要连槽位内容一起判，放到 ST 扫完后再算）
  for (const item of scope.cards) {
    if (!chain.includes(item.library)) {
      inactive.push({ ...item, note: `本次基线链不含 knowledge/${item.library}/，与本次任务无关` });
      continue;
    }
    const ids = libCardIds(item.library);
    if (ids && !ids.has(item.cardId)) stale.push(item);
  }

  if (fs.existsSync(KNOWN)) {
    for (const file of fs.readdirSync(KNOWN).filter(f => /^ST-\d+.*\.md$/.test(f)).sort()) {
      const abs = path.join(KNOWN, file);
      const original = fs.readFileSync(abs, 'utf8');
      // 阶段名来自 ST 文件名（ST-009-小结算.md → 小结算）：规则按名称匹配，不看编号
      const stageName = (file.match(/^ST-\d+-(.*)\.md$/) || [])[1] || '';
      const { text: next, removed: hits } = stripCards(original, isOutOfScope, stageName);
      if (!hits.length) continue;
      fs.writeFileSync(abs, next, 'utf8');
      touchedFiles += 1;
      for (const hit of hits) {
        removed.push({
          cardId: hit.id, name: hit.name,
          stage: (file.match(/^(ST-\d+)/) || [])[1] || '',
          library: hit.match.rule?.exact ? (hit.match.rule.id.split('|')[0] || '—') : '（按范围规则）',
          ruleId: hit.match.rule?.id || '',
          reason: hit.match.rule?.reason || '',
          ruleName: hit.match.rule?.name || '',
          why: (hit.match.hits || []).join('、'),
          markedAt: hit.match.rule?.at || null,
          file,
        });
      }
    }
  }
  // FGUI 交付副本（产物页/预览/下载展示用）同步剔除，已剔除的卡不会重复计入 removed
  const DELIVERABLES = null;
  if (DELIVERABLES && fs.existsSync(DELIVERABLES)) {
    for (const file of fs.readdirSync(DELIVERABLES).filter(f => /^ST-\d+.*\.md$/.test(f)).sort()) {
      const abs = path.join(DELIVERABLES, file);
      const original = fs.readFileSync(abs, 'utf8');
      const stageName = (file.match(/^ST-\d+-(.*)\.md$/) || [])[1] || '';
      const { text: next, removed: hits } = stripCards(original, isOutOfScope, stageName);
      if (hits.length) fs.writeFileSync(abs, next, 'utf8');
    }
  }
  // 索引已拦截：规则在链上的库里有命中，但本次 ST 里没删到任何卡（Agent 从索引里就看不到，自然没写）
  for (const rule of scope.rules) {
    if (removed.some(item => item.ruleId === rule.id)) continue;
    let hit = null;
    for (const library of chain) {
      const dir = [path.join(WORKSPACE, 'knowledge', library), path.join(KNOWLEDGE_ROOT, library)].find(d => fs.existsSync(d));
      if (!dir) continue;
      for (const file of fs.readdirSync(dir).filter(f => /^ST-\d+.*\.md$/.test(f))) {
        const text = fs.readFileSync(path.join(dir, file), 'utf8');
        for (const block of text.split(/^####\s/m).slice(1)) {
          const lines = (`#### ${block}`).split(String.fromCharCode(10));
          const name = (lines[0].match(/^####\s+\S+\s+(.*)$/) || [])[1] || '';
          const id = (lines[0].match(/^####\s+(\S+)/) || [])[1] || '';
          const stageName = (file.match(/^ST-\d+-(.*)\.md$/) || [])[1] || '';
          if (matchCard({ id, name, slots: cardSlots(lines), library, stageName }, { rules: [rule], cards: [] })) { hit = { id, name, library }; break; }
        }
        if (hit) break;
      }
      if (hit) break;
    }
    if (hit) preblocked.push({ cardId: hit.id, name: hit.name, stage: '—', library: hit.library, reason: rule.reason });
  }

  const report = {
    generatedAt: new Date().toISOString(), game, chain,
    scopeFile: scope.file ? path.relative(WORKSPACE, scope.file).split(path.sep).join('/') : null,
    removed, preblocked, inactive, stale, touchedFiles,
  };
  fs.mkdirSync(DIFF, { recursive: true });
  fs.writeFileSync(path.join(DIFF, 'out-of-scope-removed.md'), toMarkdown(report), 'utf8');

  if (json) console.log(JSON.stringify({ ok: true, removed: removed.length, preblocked: preblocked.length, inactive: inactive.length, stale: stale.length, files: touchedFiles }));
  else console.log(`范围外剔除：ST 中删除 ${removed.length} 张（${touchedFiles} 个文件），索引已拦截 ${preblocked.length} 张，未生效 ${inactive.length} 条，已失效 ${stale.length} 条。记录：run/${GAME_ID}/spec-structure/diff/out-of-scope-removed.md`);
} catch (error) {
  if (json) { console.log(JSON.stringify({ ok: false, error: error.message })); process.exit(1); }
  throw error;
}

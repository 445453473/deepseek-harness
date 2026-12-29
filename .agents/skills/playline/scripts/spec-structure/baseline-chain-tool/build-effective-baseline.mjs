// 有效基线索引：沿基线链（根→叶）合并各库的 ST 卡与配置表，按「子库优先、父库兜底」产出确定性索引。
// 下游拆点/写卡只读这个索引判断「沿用 / 覆盖 / 新增」，不再让 Agent 自己逐个打开文件上溯。
//
// 用法：node scripts/spec-structure/baseline-chain-tool/build-effective-baseline.mjs <玩法目录名> [--json]
//   读 run/<gameId>/spec-structure/diff/baseline.md 里的基线链（缺失时回退到单层推荐目录）
//   写 run/<gameId>/spec-structure/diff/effective-baseline.json（给脚本）与 effective-baseline.md
//   环境变量 XC_WORKSPACE（工作区根）、XC_KNOWLEDGE_ROOT（knowledge 根）由后端传入；本机手工跑默认仓库根
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { resolveChain, setKnowledgeRoot } from './baseline-chain-lib.mjs';
import { matchCard, normalizeScope } from './out-of-scope-match.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// 工作区根：Agent 在任务工作区里运行时 cwd 就是工作区；后端调用时通过 XC_WORKSPACE 指定。默认仓库根（本机手工跑）。
const WORKSPACE = path.resolve(process.env.XC_WORKSPACE || process.cwd());
// 本文件在 scripts/spec-structure/baseline-chain-tool/ 下，向上 3 层是仓库根
const REPO = path.resolve(__dirname, '../../..');
const KNOWLEDGE = process.env.XC_KNOWLEDGE_ROOT
  ? path.resolve(process.env.XC_KNOWLEDGE_ROOT)
  : (() => {
      const info = JSON.parse(fs.readFileSync(path.join(WORKSPACE, 'req', 'xc_spce_info.json'), 'utf8'));
      const profile = String(info.project_profile || '').trim();
      if (!profile) throw new Error('req/xc_spce_info.json 缺少 project_profile');
      return path.join(WORKSPACE, 'packs', profile, 'specs');
    })();

const game = process.argv[2];
if (!game) throw new Error('缺少玩法目录名参数');
const GAME_ID = (() => {
  if (process.env.XC_GAME_ID && process.env.XC_GAME_ID.trim()) return process.env.XC_GAME_ID.trim();
  try {
    const settings = JSON.parse(fs.readFileSync(path.join(WORKSPACE, 'req', 'xc_spce_info.json'), 'utf8'));
    if (settings.game_id) return String(settings.game_id).trim();
  } catch { /* 无身份文件时后面报错 */ }
  return '';
})();
if (!GAME_ID) throw new Error('无法确定 game_id：请准备 req/xc_spce_info.json');
const DIFF = path.join(WORKSPACE, 'run', GAME_ID, 'spec-structure', 'diff');
const json = process.argv.includes('--json');

setKnowledgeRoot(KNOWLEDGE);

const CONFIG_ID = /^C-[A-Z][A-Z0-9]*-\d{2}$/;

// 范围外规则（R4）：**按功能范围（关键词）**匹配，不按卡片 ID。
// 任务快照优先（任务用的是建任务时那一份），回退到 knowledge 根；旧格式「库|卡ID」仍兼容。
function readOutOfScope() {
  const candidates = [
    path.join(WORKSPACE, 'knowledge', '规则检查', 'out-of-scope.json'),
    path.join(KNOWLEDGE, '规则检查', 'out-of-scope.json'),
  ];
  for (const file of candidates) {
    if (!fs.existsSync(file)) continue;
    try {
      const raw = JSON.parse(fs.readFileSync(file, 'utf8'));
      return { file, ...normalizeScope(raw) };
    } catch { /* 坏文件当没有，避免整个索引生成失败 */ }
  }
  return { file: null, rules: [], cards: [] };
}

// 从 baseline.md 读基线链：优先机器区块，回退到单层推荐目录
function readChainFromBaseline() {
  const text = fs.readFileSync(path.join(DIFF, 'baseline.md'), 'utf8');
  const block = text.match(/<!-- XC_BASELINE_CHAIN_START -->[\s\S]*?<!-- XC_BASELINE_CHAIN_END -->/);
  if (block) {
    const line = block[0].match(/基线链（根→叶）：(.+)/);
    if (line) return line[1].split('→').map(s => s.trim().replace(/^`?knowledge\//, '').replace(/\/`?$/, '')).filter(Boolean);
  }
  const single = text.match(/^[-*]\s*(?:\*\*)?\s*(?:推荐目录|推荐基线|基线目录)\s*(?:\*\*)?\s*[：:]\s*[`'"「]?\s*knowledge\/([^/`'"」\s|]+)\/?/m);
  return single ? resolveChain(single[1]).chain : [];
}

// 解析一个库的 ST 文件：卡（#### ID 名称 + 槽位）与配置表（| ID | ... | 行）
function parseLib(name) {
  const dir = path.join(KNOWLEDGE, name);
  const stages = [];
  for (const file of fs.readdirSync(dir).filter(f => /^ST-\d+.*\.md$/.test(f)).sort()) {
    const raw = fs.readFileSync(path.join(dir, file), 'utf8');
    // 任务副本可能带 **FGUI交付** 内联块，索引只看规则正文
    const body = raw.replace(/^\*\*FGUI交付\*\*[^\n]*(?:\n(?!####\s|##\s)[^\n]*)*/gm, '');
    const lines = body.split(/\r?\n/);
    // name 是阶段名（ST-009-小结算.md → 小结算），范围规则按名称匹配而不是编号
    const stage = { code: file.match(/^(ST-\d+)/)[1], name: (file.match(/^ST-\d+-(.*)\.md$/) || [])[1] || '', file, head: lines[0], config: null, cards: [] };
    let cur = null;
    for (const line of lines.slice(1)) {
      if (/^####\s/.test(line)) {
        const m = line.match(/^####\s+(\S+)\s+(.*)$/);
        cur = { id: m[1], name: m[2], stage: stage.code, slots: {} };
        stage.cards.push(cur);
        continue;
      }
      if (/^\|/.test(line)) {
        if (!stage.config) stage.config = [];
        stage.config.push(line.split('|').slice(1, -1).map(s => s.trim()));
        continue;
      }
      const sm = line.match(/^-\s+\*\*([^*]+)\*\*：(.*)$/);
      if (sm && cur) cur.slots[sm[1].trim()] = sm[2].trim();
    }
    stages.push(stage);
  }
  return { name, stages };
}

// 配置表行：全文库有「取值」列，差异库有「差异 / 基座取值 / 本玩法取值」列，两种都认
function configRows(lib) {
  const rows = [];
  for (const st of lib.stages) {
    if (!st.config || st.config.length < 3) continue;
    const head = st.config[0];
    const col = key => head.findIndex(h => h === key);
    const id = col('ID'), item = col('项'), diff = col('差异'), value = col('取值'), base = col('基座取值'), own = col('本玩法取值');
    for (const row of st.config.slice(2)) {
      const rid = (row[id] || '').replace(/`/g, '');
      if (!CONFIG_ID.test(rid)) continue;
      rows.push({
        id: rid, item: row[item] || '', stage: st.code,
        diff: diff >= 0 ? (row[diff] || '') : '',
        // 全文库：取值即有效值；差异库：本玩法取值为有效值，没有则用取值
        value: own >= 0 ? (row[own] || '') : value >= 0 ? (row[value] || '') : '',
        baseValue: base >= 0 ? (row[base] || '') : '',
      });
    }
  }
  return rows;
}

function build() {
  const chain = readChainFromBaseline();
  if (!chain.length) throw new Error('baseline.md 里没有识别到基线链或推荐目录');
  const resolved = resolveChain(chain.at(-1));
  if (!resolved.ok) throw new Error(`基线链不合法：${resolved.errors.join('；')}`);
  const libs = resolved.chain.map(parseLib);

  // 范围外剔除是本模块的**第一个**拦截点：Agent 拿到的索引里根本没有这张卡，
  // 它不会写出这张卡，也不会因为「新增且基座无此节点」去新建组件。
  const scope = readOutOfScope();
  const excluded = [];
  // 按关键词判定：卡名或槽位内容命中任一规则的任一关键词即算范围外（旧的精确条目按库+ID 兜底）
  // 阶段名去掉 ST 编号：规则按名称匹配（如「小结算」），新玩法换了编号也能命中
  const isOutOfScope = (library, card, stageLabel) => matchCard(
    { id: card.id, name: card.name, slots: card.slots || {}, library, stageName: String(stageLabel || '').replace(/^ST-\d+\s*/, '') },
    { rules: scope.rules, cards: scope.cards },
  );

  // 根 → 叶 顺序遍历，后出现的同 ID 覆盖前面的（子库优先、父库兜底）
  const configs = new Map();
  const cards = new Map();
  const conflicts = [];
  for (const lib of libs) {
    for (const row of configRows(lib)) {
      const prev = configs.get(row.id);
      const entry = {
        id: row.id, item: row.item, stage: row.stage, value: row.value,
        sourceLibrary: lib.name, sourceFile: `knowledge/${lib.name}/${lib.stages.find(s => s.code === row.stage)?.file}`,
        overrides: prev ? prev.sourceLibrary : null,
      };
      if (prev && row.diff === '删除') { configs.delete(row.id); conflicts.push({ ...entry, kind: 'deleted-by-child' }); continue; }
      configs.set(row.id, entry);
    }
    for (const st of lib.stages) {
      for (const card of st.cards) {
        const hit = isOutOfScope(lib.name, card, st.name || st.code);
        if (hit) {
          excluded.push({
            cardId: card.id, name: card.name, stage: card.stage,
            sourceLibrary: lib.name, sourceFile: `knowledge/${lib.name}/${st.file}`,
            ruleName: hit.rule?.name || '', ruleId: hit.rule?.id || '',
            why: (hit.hits || []).join('、'),
            reason: hit.rule?.reason || '', markedAt: hit.rule?.at || null,
          });
          continue;
        }
        const prev = cards.get(card.id);
        cards.set(card.id, {
          id: card.id, name: card.name, stage: card.stage,
          sourceLibrary: lib.name, sourceFile: `knowledge/${lib.name}/${st.file}`,
          // 差异槽：修改 / 新增 / 与基线相同 等，由各库卡自己的「差异」槽决定；没有就留空
          diff: card.slots['差异'] || '',
          overrides: prev ? prev.sourceLibrary : null,
          slots: card.slots,
        });
      }
    }
  }

  const result = {
    schemaVersion: 1,
    game,
    chain: resolved.chain,
    generatedAt: new Date().toISOString(),
    rule: '子库优先、父库兜底；同 ID 以靠近本玩法的层为准',
    layers: resolved.layers.map(l => ({ name: l.name, type: l.type, fingerprint: l.fingerprint })),
    configurations: [...configs.values()],
    cards: [...cards.values()],
    conflicts,
    // 范围外剔除证据：谁被剔、为什么、拦截层级（下游写卡与预览都按这里对齐）
    outOfScope: { source: scope.file, excluded },
  };
  return result;
}

function toMarkdown(result) {
  const out = [`# 有效基线索引：${result.game}`, '',
    `- 基线链（根→叶）：${result.chain.map(n => `knowledge/${n}/`).join(' → ')}`,
    `- 合并规则：${result.rule}`, `- 生成时间：${result.generatedAt}`, '',
    '## 各层', '',
    ...result.layers.map(l => `- ${l.name}（${l.type}，${l.fingerprint}）`), ''];
  out.push(`## 配置项（${result.configurations.length}）`, '', '| ID | 项 | 有效取值 | 来源库 | 覆盖了 |', '| --- | --- | --- | --- | --- |');
  for (const c of result.configurations) out.push(`| ${c.id} | ${c.item} | ${c.value.replace(/\|/g, '\\|').slice(0, 80)} | ${c.sourceLibrary} | ${c.overrides || '—'} |`);
  out.push('', `## 卡片（${result.cards.length}）`, '', '| ID | 名称 | 阶段 | 差异 | 来源库 | 覆盖了 |', '| --- | --- | --- | --- | --- | --- |');
  for (const c of result.cards) out.push(`| ${c.id} | ${c.name} | ${c.stage} | ${c.diff} | ${c.sourceLibrary} | ${c.overrides || '—'} |`);
  if (result.outOfScope?.excluded?.length) {
    out.push('', `## 范围外剔除（${result.outOfScope.excluded.length} 张，不在上表内）`, '');
    for (const item of result.outOfScope.excluded) {
      out.push(`- ${item.cardId} ${item.name}（${item.stage} · ${item.sourceLibrary}）：命中「${item.ruleName || item.ruleId}」${item.why ? `（${item.why}）` : ''}；原因：${item.reason || '（未填原因）'}`);
    }
    out.push('', '这些卡本期不施工：不写卡、不交付、不落位、不出美术资源。');
  }
  if (result.conflicts.length) {
    out.push('', `## 冲突（${result.conflicts.length}）`, '');
    for (const c of result.conflicts) out.push(`- ${c.id}（${c.item}）：${c.kind}，来源 ${c.sourceLibrary}`);
  }
  out.push('', '查表规则：写卡/配置 ID 先在这里查；有就沿用并标注来源库，没有才是本玩法新增。', '');
  return out.join('\n');
}

try {
  const result = build();
  fs.writeFileSync(path.join(DIFF, 'effective-baseline.json'), JSON.stringify(result, null, 2), 'utf8');
  fs.writeFileSync(path.join(DIFF, 'effective-baseline.md'), toMarkdown(result), 'utf8');
  if (json) console.log(JSON.stringify({ ok: true, chain: result.chain, configurations: result.configurations.length, cards: result.cards.length, conflicts: result.conflicts.length }));
  else console.log(`有效基线索引已生成：${result.chain.join(' → ')}；配置 ${result.configurations.length} 项，卡 ${result.cards.length} 张，冲突 ${result.conflicts.length} 处`);
} catch (error) {
  if (json) { console.log(JSON.stringify({ ok: false, error: error.message })); process.exit(1); }
  throw error;
}

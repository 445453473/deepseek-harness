// 第 4 步辅助检查：形态、槽序、ID 归属、引用完整性与原子点信号落地
// 用法：node skills/structure-spec/structure-diff/scripts/check-cards.js <玩法目录名>
// 只做确定性检查与低分筛查，不判断原子点该归哪张卡，也不改写 check.md 的逐条结论。
const fs = require('fs');
const path = require('path');

const OPEN_RANGE = /(?<![不未])(?:含|包括)[^。；\n]{0,24}(?:及|和|与)[^。；\n]{0,16}(?:平胡|小七对|清七对|混七对|七对|大对子|大胡|牌型|番型)|等特定|等牌型|等相关番?|其他大胡/;
const OPEN_OTHERWISE = /其他大胡|等牌型|等番型|等相关/;
const CLOSED_MARK = /仅|只|凡|全部|四组一将|七对类/;
const TYPE_NAMES = ['清七对', '混七对', '小七对', '龙爪背', '龙背爪', '大对子', '字一色', '清一色', '一条龙', '平胡', '七对'];
const ENTRY_NAMES = ['抢杠胡', '十老头', '查叫', '抢胡', '抢杠', '接炮', '点炮'];

function hasOpenRange(text) {
  return OPEN_RANGE.test(String(text || ''));
}

function hasOpenOtherwise(text) {
  return OPEN_OTHERWISE.test(String(text || ''));
}

function namedObjects(text, names) {
  const value = String(text || '');
  const sorted = [...names].sort((a, b) => b.length - a.length);
  const hits = [];
  let rest = value;
  for (const name of sorted) {
    if (rest.includes(name)) {
      hits.push(name);
      rest = rest.split(name).join('\0');
    }
  }
  return hits;
}

function missingNamedObjects(sourceText, targetText, names) {
  return namedObjects(sourceText, names).filter(name => !String(targetText || '').includes(name));
}

function missingAcceptCoverage(cardId, cardName, cond, otherwise, accept) {
  if (!/^R-FAN-/.test(cardId)) return [];
  const missing = [];
  const condTypes = namedObjects(cond, TYPE_NAMES);
  // 只有条件本身在列适用范围时，才要求验收逐项覆盖；「替代清一色和普通七对」这类关联说明不算名单。
  if (condTypes.length >= 2 && /仅|只适用于|适用于|含|包括|均可|都可/.test(String(cond || ''))) {
    missing.push(...missingNamedObjects(cond, accept, TYPE_NAMES));
  }
  // 另加番卡若在条件或否则里点名不计入口，验收要能对上这些入口。
  const closedSlots = `${cond || ''} ${otherwise || ''}`;
  if (/门清|全求人|无鸡|报听/.test(String(cardName || ''))) {
    const negated = String(closedSlots).split(/[。；]/).filter(clause => /不计|不加|不成立|不触发|不算/.test(clause)).join(' ');
    const skip = /全求人/.test(String(cardName || '')) ? /^(接炮|点炮|抢杠胡)$/ : /^抢杠胡$/;
    missing.push(...missingNamedObjects(negated, accept, ENTRY_NAMES).filter(name => !skip.test(name)));
  }
  if (/两类七对/.test(String(cond || ''))) {
    if (!/小七对|七对/.test(String(accept || ''))) missing.push('小七对');
    if (!/龙爪背|龙背爪/.test(String(accept || ''))) missing.push('龙爪背');
  }
  return [...new Set(missing)];
}

function fanTableRow(table, name) {
  return String(table || '').split(/\r?\n|；/).find(line => new RegExp(`\\|\\s*${name}\\s*\\|`).test(line)) || '';
}

function scopeKind(text) {
  const value = String(text || '');
  if (hasOpenRange(value) || /仅平胡|仅适用于平胡/.test(value)) return 'restricted';
  if (/四组一将|七对类/.test(value) || (/自摸/.test(value) && /无碰|无明副露|允许暗杠/.test(value) && !/仅平胡|含平胡/.test(value))) return 'structure';
  return 'other';
}

const ROOT = process.cwd();
const game = process.argv[2];
if (!game) throw new Error('缺少玩法目录名参数');
const { paths, resolveKnowledgeLib } = require('./lib/xc-context');
const { loadFrozenCards, detectFrozenCard } = require('./lib/frozen-cards');
const ctx = paths(ROOT, game);
const DIFF = ctx.diff;
const OWN = ctx.st;
const frozen = loadFrozenCards();

const SLOTS = {
  R: ['差异', '基座', '触发', '条件', '否则', '结果', '验收'],
  T: ['差异', '基座', '起点', '步骤', '中断', '结束'],
  N: ['差异', '基座', '键', '初值', '加一', '重置', '读取'],
  M: ['差异', '基座', '键', '写入', '生效', '清除', '小局开始'],
  F: ['差异', '基座', '输入', '公式', '不计入', '例子'],
  K: ['差异', '基座', '取档键', '表', '表里没有的档', '多档同时'],
  P: ['差异', '基座', '入账时点', '分配顺序', '一笔怎么分', '余额用尽', '展示用哪一份数', '例子'],
  V: ['差异', '基座', '挂', '出现条件', '位置', '文案格式', '不出现', '保持到'],
  I: ['差异', '基座', '挂', '触发', '控件', '允许', '禁止', '同次其余操作', '反馈文案'],
  A: ['差异', '基座', '挂', '起播', '位置', '画面', '顺序', '结束', '播完进入'],
};
// ST-002 配置表卡（基座格式）：固定回槽，不写差异/基座（差异与基座取值在表的列里）
const CONFIG_CARD_ID = 'K-ROOM-01';
const CONFIG_CARD_SLOTS = ['取档键', '表', '表里没有的档', '多档同时'];

const CONFIG_HEADER = 'ID|项|差异|基座取值|本玩法取值|作用域|何时生效';
// 基座格式：多一列「创房字段/面板」；旧的 7 列仍兼容
const CONFIG_HEADER_V2 = 'ID|项|差异|基座取值|本玩法取值|创房字段/面板|作用域|何时生效';
function tableCells(line) {
  return line.split('|').slice(1, -1).map(s => s.trim());
}
function isConfigHeader(line) {
  if (!/^\|/.test(line)) return false;
  const head = tableCells(line).join('|').replace(/\s/g, '');
  return head === CONFIG_HEADER || head === CONFIG_HEADER_V2;
}

function parseLib(dir) {
  const stages = [];
  for (const file of fs.readdirSync(dir).filter(f => /^ST-\d+.*\.md$/.test(f)).sort()) {
    const lines = fs.readFileSync(path.join(dir, file), 'utf8').split(/\r?\n/);
    const stage = { code: file.match(/^(ST-\d+)/)[1], file, head: lines[0], config: null, configMeta: [], cards: [], firstCardLine: null };
    let cur = null;
    for (let index = 1; index < lines.length; index++) {
      const line = lines[index];
      if (/^####\s/.test(line)) {
        const m = line.match(/^####\s+(\S+)\s+(.*)$/);
        cur = { id: m[1], name: m[2], slots: [], fgui: [], fguiComponent: '', stage: stage.code, referenceImages: [], referenceStatuses: [], refOffset: null };
        stage.cards.push(cur);
        if (stage.firstCardLine === null) stage.firstCardLine = index + 1;
        continue;
      }
      if (/^\|/.test(line)) {
        if (!stage.config) stage.config = [];
        stage.config.push(tableCells(line));
        if (isConfigHeader(line)) stage.configMeta.push({ headerLine: index + 1, cardAtHeader: cur?.id || null });
        continue;
      }
      const fgui = line.match(/^-\s+\*\*FGUI交付\*\*：\s*$/);
      if (fgui && cur) { cur.fgui.push([]); continue; }
      const fguiItem = line.match(/^\s{2}-\s+\*\*([^*]+)\*\*：(.*)$/);
      if (fguiItem && cur?.fgui.length) {
        cur.fgui.at(-1).push(fguiItem[1].trim());
        if (fguiItem[1].trim() === '组件') cur.fguiComponent = (fguiItem[2] || '').trim();
        continue;
      }
      // V 卡参考图：非槽位元信息，必须在通用槽位正则之前匹配，不能进 slots（否则槽数校验会失败）
      const refImage = line.match(/^-\s+\*\*参考图\*\*：(.*)$/);
      if (refImage && cur) { if (cur.refOffset === null) cur.refOffset = cur.slots.length; cur.referenceImages.push(refImage[1].trim()); continue; }
      const refStatus = line.match(/^-\s+\*\*参考图状态\*\*：(.*)$/);
      if (refStatus && cur) { cur.referenceStatuses.push(refStatus[1].trim()); continue; }
      const sm = line.match(/^-\s+\*\*([^*]+)\*\*：(.*)$/);
      if (sm && cur) cur.slots.push({ k: sm[1].trim(), v: sm[2].trim() });
    }
    stages.push(stage);
  }
  return stages;
}

// 沿 index.md 的基线声明向上展开
// 父基线来源：新元数据「- 父基线：knowledge/X/」优先，旧「- 目录：`knowledge/X/`」兼容
function chain(gameDir) {
  const out = [];
  let cur = gameDir;
  for (let i = 0; i < 8; i++) {
    const indexPath = path.join(cur, 'index.md');
    const text = fs.readFileSync(indexPath, 'utf8');
    const meta = (text.match(/^[-*]\s*(?:\*\*)?父基线(?:\*\*)?\s*[：:]\s*`?knowledge\/([^/`\s]+)\/?`?/m) || [])[1];
    const legacy = (text.match(/^-\s*目录：`([^`]+)`/m) || [])[1];
    const own = path.basename(cur);
    const legacyName = legacy ? legacy.replace(/^knowledge\//, '').replace(/\/$/, '') : '';
    // 变体差异库的「## 基线 · 目录」才是本库的直接基线；其「父基线」行描述的是基线的上级。
    // 新的基座型差异库（回同步后）没有目录行，退到元数据「父基线」。
    const base = legacyName && legacyName !== own ? legacy : (meta ? `knowledge/${meta}/` : '');
    out.unshift(cur);
    if (!base) break;
    cur = resolveKnowledgeLib(base);
  }
  return out;
}

// 双算校验：后端生成的 effective-baseline.json 与本脚本自己的链展平必须一致，不一致说明两套解析语义分叉，必须失败。
// 有效索引存在时才校验（老任务没有）；链比对「根→叶」顺序，卡与配置 ID 集合比对大小与差集。
function crossCheckEffective(dirs, baseConfigs) {
  const file = path.join(DIFF, 'effective-baseline.json');
  if (!fs.existsSync(file)) return [];
  let effective;
  try { effective = JSON.parse(fs.readFileSync(file, 'utf8')); } catch (e) { return [`effective-baseline.json 解析失败：${e.message}`]; }
  const problems = [];
  // 链：本脚本 dirs 是根→叶且含本玩法自身（最后一项），有效索引只到叶基线（不含本玩法），比对时去掉末项
  const mineChain = dirs.slice(0, -1).map(d => path.basename(d));
  if (mineChain.join('|') !== effective.chain.join('|')) {
    problems.push(`基线链不一致：check-cards 展平为「${mineChain.join(' → ')}」，有效索引为「${effective.chain.join(' → ')}」`);
  }
  // 范围外剔除是「按层」生效的：excluded 只剔除命中层的那张卡，父库同 ID 仍可兜底
  const scopeExcluded = new Set((effective.outOfScope?.excluded || []).map(e => `${e.sourceLibrary}|${e.cardId}`));
  const myCards = new Set();
  for (const dir of dirs.slice(0, -1)) {
    const libName = path.basename(dir);
    for (const st of parseLib(dir)) for (const card of st.cards) {
      if (scopeExcluded.has(`${libName}|${card.id}`)) continue;
      myCards.add(card.id);
    }
  }
  const myConfigs = new Set(baseConfigs.map(r => r.id));
  const efCards = new Set(effective.cards.map(c => c.id));
  const efConfigs = new Set(effective.configurations.map(c => c.id));
  const diff = (a, b) => [...a].filter(x => !b.has(x));
  // 索引包含「删除」语义，被叶库删掉的配置不在有效集合里；check-cards 的 baseConfigs 不含删除处理，所以只比「索引有而我没展平到」的方向
  const onlyEf = diff(efCards, myCards);
  const onlyMine = diff(myCards, efCards);
  if (onlyEf.length) problems.push(`有效索引有但这些基线卡未展平到：${onlyEf.slice(0, 5).join('、')}${onlyEf.length > 5 ? ' …' : ''}`);
  if (onlyMine.length) problems.push(`基线卡已展平但有效索引没有：${onlyMine.slice(0, 5).join('、')}${onlyMine.length > 5 ? ' …' : ''}`);
  const cfgOnlyEf = diff(efConfigs, myConfigs);
  const cfgOnlyMine = diff(myConfigs, efConfigs);
  if (cfgOnlyEf.length) problems.push(`有效索引有但这些基线配置未展平到：${cfgOnlyEf.slice(0, 5).join('、')}`);
  if (cfgOnlyMine.length) problems.push(`基线配置已展平但有效索引没有（或已被叶库删除）：${cfgOnlyMine.slice(0, 5).join('、')}`);
  return problems;
}

const dirs = chain(OWN);
const own = parseLib(OWN);
const baseStages = dirs.slice(0, -1).flatMap(d => parseLib(d));
const baseIds = new Set(baseStages.flatMap(s => s.cards.map(c => c.id)));
const baseNames = new Map();
for (const st of baseStages) for (const c of st.cards) baseNames.set(c.id, c.name);
const ownIds = new Set(own.flatMap(s => s.cards.map(c => c.id)));

// 配置表：ID 规则 C-领域-两位序号，跨层沿用；卡片里取值来自配置项时括号标 ID
const CONFIG_ID = /^C-[A-Z][A-Z0-9]*-\d{2}$/;
function configRows(stages) {
  const rows = [];
  for (const st of stages) {
    if (!st.config || st.config.length < 3) continue;
    const head = st.config[0].map(h => h.trim());
    const cols = { id: head.indexOf('ID'), item: head.indexOf('项'), diff: head.indexOf('差异'), value: head.indexOf('本玩法取值') };
    for (const row of st.config.slice(2)) {
      if (!row[cols.id] && !row[cols.item]) continue;
      rows.push({ stage: st.code, id: (row[cols.id] || '').replace(/`/g, ''), item: row[cols.item] || '', diff: cols.diff >= 0 ? (row[cols.diff] || '') : '', value: cols.value >= 0 ? (row[cols.value] || '') : '' });
    }
  }
  return rows;
}
const ownConfigs = configRows(own);
const baseConfigs = configRows(baseStages);const baseConfigIds = new Set(baseConfigs.map(r => r.id));
const ownConfigIds = new Set(ownConfigs.map(r => r.id));
const knownIds = new Set([...ownIds, ...baseIds, ...ownConfigIds, ...baseConfigIds]);

const problems = [];
const warnings = [];
const pendingSlots = [];
// 参考图清单（第 2 步 reference-images.js 产出）：只用于校验路径来自本次原文；文件不存在时要求写缺失状态，不阻断
function loadReferenceImages() {
  const file = path.join(DIFF, 'reference-images.json');
  if (!fs.existsSync(file)) return null;
  try {
    const data = JSON.parse(fs.readFileSync(file, 'utf8'));
    const images = Array.isArray(data.images) ? data.images : [];
    return { allowed: new Set(images.map(item => item.path)) };
  } catch (e) {
    problems.push(`reference-images.json 解析失败：${e.message}`);
    return null;
  }
}
const refImages = loadReferenceImages();
const MISSING_STATUS = /缺少参考图/;
// 双算校验先行：两套链解析不一致时后续校验都不可信
problems.push(...crossCheckEffective(dirs, baseConfigs));
// 规则卡和动效的顺序槽不承载画面。字样、颜色、高亮、压暗、放大、再掷一次必须落在自己的 A/V/I 卡上。
const RULE_PREFIX = new Set(['R', 'T', 'N', 'M', 'F', 'K', 'P']);
const DISPLAY_LEAK = /播放「[^」]{1,16}」|提示「[^」]+」|金黄色|浅蓝灰|红色高亮|常驻标签|再掷一次|皮包括|有对应皮|叠红|压暗/;
const ORDER_LEAK = /播放「[^」]{1,16}」|金黄色|浅蓝灰|红色高亮|压暗/;

for (const st of own) {
  if (!/^#\s+ST-\d+\s+\S/.test(st.head)) problems.push(`${st.file}：首行不是「# ST-00N 阶段名」`);
  for (const c of st.cards) {
    const prefix = (c.id.match(/^([A-Z])-/) || [])[1];
    const frozenHit = detectFrozenCard(c, frozen);
    if (frozenHit) problems.push(`${st.code} ${c.id} ${c.name}：语义命中冻结卡「${frozenHit.card.name}」（${frozenHit.reason}：${frozenHit.hits.join('、')}），不生成差异卡`);
    const isConfigCard = c.id === CONFIG_CARD_ID;
    const expect = isConfigCard ? CONFIG_CARD_SLOTS : SLOTS[prefix];
    if (!expect) { problems.push(`${st.code} ${c.id}：ID 前缀不在卡型表内`); continue; }
    const keys = c.slots.map(s => s.k);
    if (keys.length !== expect.length) problems.push(`${st.code} ${c.id}：槽数 ${keys.length}，应为 ${expect.length}`);
    if (c.fgui.length > 1) problems.push(`${st.code} ${c.id}：FGUI交付块重复`);
    if (c.fgui.length === 1) {
      const fields = c.fgui[0];
      // v2 渲染块：包/路径/组件/实例/控制器/位置/避让/怎么用；blocked 卡只输出「待人工裁决」
      const blockedOnly = fields.length > 0 && fields.every(field => field === '待人工裁决');
      // 组件=无（本玩法不做这个界面/纯程序动作）时，不需要控制器；其余情况仍要求三件套
      const noComponent = /^(无|不涉及|不提供|不需要)/.test(c.fguiComponent || '');
      const missing = ['组件', '怎么用'].filter(key => !fields.includes(key));
      if (!noComponent && !fields.includes('控制器')) missing.push('控制器');
      if (!blockedOnly && missing.length) problems.push(`${st.code} ${c.id}：FGUI交付缺少${missing.join('、')}`);
      const allowed = new Set(['包', '路径', '组件', '实例', '控制器', '怎么用', '位置', '避让', '验收', '待人工裁决']);
      if (fields.some(field => !allowed.has(field))) problems.push(`${st.code} ${c.id}：FGUI交付含非法字段`);
    }
    // 参考图元信息：只允许 V 卡、必须在全部标准槽之后、路径限定 source/ 内、缺图必须标状态
    if (c.referenceImages.length || c.referenceStatuses.length) {
      if (prefix !== 'V') problems.push(`${st.code} ${c.id}：参考图元信息只能写在 V 卡`);
      if (c.refOffset !== null && c.refOffset !== expect.length) problems.push(`${st.code} ${c.id}：参考图必须写在全部标准槽之后（保持到之后）`);
      for (const image of c.referenceImages) {
        if (!image.startsWith('source/') || image.includes('..') || image.includes('\0')) {
          problems.push(`${st.code} ${c.id}：参考图路径必须以 source/ 开头且不得越界：${image}`);
          continue;
        }
        if (refImages && !refImages.allowed.has(image)) problems.push(`${st.code} ${c.id}：参考图不在本次原文图片清单里：${image}`);
        const exists = [path.join(ROOT, ...image.split('/')), path.join(ctx.source, ...image.replace(/^source\//, '').split('/'))].some(file => fs.existsSync(file));
        const marked = c.referenceStatuses.some(value => MISSING_STATUS.test(value));
        if (!exists && !marked) problems.push(`${st.code} ${c.id}：参考图文件不存在，必须补「参考图状态：缺少参考图」：${image}`);
        if (exists && marked) problems.push(`${st.code} ${c.id}：参考图文件存在，不应标「缺少参考图」：${image}`);
      }
    }
    for (let i = 0; i < Math.max(keys.length, expect.length); i++) {
      if (keys[i] !== expect[i]) { problems.push(`${st.code} ${c.id}：第 ${i + 1} 槽是「${keys[i] || '缺'}」，应为「${expect[i]}」`); break; }
    }
    if (keys.includes('基线')) problems.push(`${st.code} ${c.id}：用了槽名「基线」，应为「基座」`);
    const diff = (c.slots.find(s => s.k === '差异') || {}).v;
    if (isConfigCard) {
      // 配置表卡：四槽固定，不写差异/基座槽；差异取值在表的「差异」列
      if (keys.includes('差异') || keys.includes('基座')) problems.push(`${st.code} ${c.id}：配置表卡不写差异/基座槽，差异与基座取值写在表的列里`);
    } else {
      if (!['修改', '新增'].includes(diff)) problems.push(`${st.code} ${c.id}：差异槽为「${diff}」`);
      if (diff === '修改' && !baseIds.has(c.id)) problems.push(`${st.code} ${c.id}：标修改但展平后的基线所有阶段都没有该 ID`);
      if (diff === '新增' && baseIds.has(c.id)) problems.push(`${st.code} ${c.id}：标新增但基线已有该 ID，应改基线 ID 或换新 ID`);
    }
    const show = c.slots.filter(s => s.k === '画面' || s.k === '文案格式').map(s => s.v).join(' ');
    const order = (c.slots.find(s => s.k === '顺序') || {}).v || '';
    if (RULE_PREFIX.has(prefix)) {
      const leaked = c.slots.filter(s => s.k !== '差异' && s.k !== '基座' && DISPLAY_LEAK.test(s.v));
      if (leaked.length) problems.push(`${st.code} ${c.id}：${leaked.map(s => s.k).join('、')}写出了画面，应改到已有的 A/V/I 卡或另开一张，这里只留 ID`);
    }
    if (prefix === 'I') {
      const leaked = c.slots.filter(s => DISPLAY_LEAK.test(s.v) && !/\b[AVI]-[A-Z0-9]+-\d{2}\b/.test(s.v));
      if (leaked.length) problems.push(`${st.code} ${c.id}：${leaked.map(s => s.k).join('、')}展开了亮度、高亮或字效，应改成展示卡 ID`);
    }
    if (ORDER_LEAK.test(order)) problems.push(`${st.code} ${c.id}：顺序槽写出了另一套画面，应拆到那张展示卡，顺序只留 ID`);
    if (/皮包括|有对应皮/.test(show) && /胡牌张|描边|来源箭头/.test(show)) {
      problems.push(`${st.code} ${c.id}：画面把番型选皮和胡牌画面写在同一槽，选皮应单独成一张动效卡`);
    }
    for (const s of c.slots) {
      if (s.v.includes('原文未写')) problems.push(`${st.code} ${c.id}：「${s.k}」仍写「原文未写」，能常规补全的直接写做法，不能的改成「待确认」并写入问题`);
      if (s.v.includes('待确认')) pendingSlots.push({ stage: st.code, id: c.id, slot: s.k });
    }
    if (prefix === 'R') {
      const cond = (c.slots.find(s => s.k === '条件') || {}).v || '';
      const otherwise = (c.slots.find(s => s.k === '否则') || {}).v || '';
      const accept = (c.slots.find(s => s.k === '验收') || {}).v || '';
      if (hasOpenRange(cond) && !CLOSED_MARK.test(cond)) {
        problems.push(`${st.code} ${c.id}：「条件」仍保留「含 / 包括 / 等 / 特定」开口，须写成封闭集合或先标「待确认」`);
      }
      if (hasOpenOtherwise(otherwise)) {
        problems.push(`${st.code} ${c.id}：「否则」仍写开口例外，须改成与条件对应的封闭例外`);
      }
      const missingAccept = missingAcceptCoverage(c.id, c.name, cond, otherwise, accept);
      if (missingAccept.length) {
        problems.push(`${st.code} ${c.id}：「验收」未覆盖条件或否则点名的对象：${missingAccept.join('、')}`);
      }
    }
  }
  if (st.code === 'ST-002') {
    // ST-002 是纯配置阶段：只允许 K-ROOM-01 配置表卡，其余卡（选档/交互/展示/判定）归对应阶段（开局前准备的归 ST-001）
    for (const card of st.cards) {
      if (card.id !== CONFIG_CARD_ID) problems.push(`${st.code}：ST-002 只写 ${CONFIG_CARD_ID} 配置表卡，${card.id} 应归到对应阶段（开局前准备的选档/交互/展示卡归 ST-001）`);
    }
    const configTables = st.configMeta || [];
    for (const table of configTables) {
      if (table.cardAtHeader) {
        if (table.cardAtHeader !== CONFIG_CARD_ID) problems.push(`${st.code}：配置表位于卡内（${table.cardAtHeader}），配置表只能写在 ${CONFIG_CARD_ID} 卡的「表」槽里`);
      } else if (st.firstCardLine !== null && st.firstCardLine < table.headerLine) {
        problems.push(`${st.code}：配置表前出现卡头，配置表必须写在第一张卡 ${CONFIG_CARD_ID} 里`);
      }
    }
    if (st.config && !configTables.length) problems.push(`${st.code}：配置表列不是「ID｜项｜差异｜基座取值｜本玩法取值｜创房字段/面板｜作用域｜何时生效」`);
  }
}

// 配置项：ID 格式、重复、跨层归属
const seenConfig = new Map();
for (const row of ownConfigs) {
  const label = `${row.stage} 配置项「${row.item || '未命名'}」`;
  if (!CONFIG_ID.test(row.id)) problems.push(`${label} 的 ID「${row.id || '缺'}」不符合 C-领域-两位序号`);
  if (seenConfig.has(row.id)) problems.push(`${row.stage} 配置项 ID 重复：${row.id}（另见「${seenConfig.get(row.id).item}」）`);
  seenConfig.set(row.id, row);
  if (!['修改', '新增', '删除'].includes(row.diff)) problems.push(`${label} 的差异槽为「${row.diff}」，应为 修改 / 新增 / 删除`);
  if (row.diff === '修改' && !baseConfigIds.has(row.id)) problems.push(`${label} 标修改但基线配置表没有该 ID`);
  if (row.diff === '新增' && baseConfigIds.has(row.id)) problems.push(`${label} 标新增但基线配置表已有该 ID`);
  if (row.diff === '删除' && !baseConfigIds.has(row.id)) problems.push(`${label} 标删除但基线配置表没有该 ID`);
}

// 条件写全：配置行、番型表、主判定卡、牌例必须同口径
const ruleCards = own.flatMap(st => st.cards.filter(card => /^R-/.test(card.id)).map(card => ({ ...card, stage: st.code })));
const fanTableCards = own.flatMap(st => {
  const card = st.cards.find(item => item.id === 'K-FAN-01');
  if (!card) return [];
  // 表体行在解析时进了 stage.config，不能只读「表」槽首行。
  const slot = (card.slots.find(s => s.k === '表') || {}).v || '';
  const rows = (st.config || []).map(row => row.join('|')).join('\n');
  return [{ ...card, stage: st.code, tableText: `${slot}\n${rows}` }];
});
const exampleTexts = own.flatMap(st => [
  ...st.cards.flatMap(card => card.slots.filter(slot => slot.k === '例子' || slot.k === '验收').map(slot => slot.v)),
  ...(st.config || []).map(row => row.join(' ')),
]);
for (const card of ruleCards) {
  const cond = (card.slots.find(s => s.k === '条件') || {}).v || '';
  const configRow = ownConfigs.find(row => row.item && card.name && row.item.includes(card.name));
  if (configRow && hasOpenRange(configRow.value) && !CLOSED_MARK.test(configRow.value)) {
    problems.push(`${configRow.stage} ${configRow.id}「${configRow.item}」本玩法取值仍保留范围开口，须与 ${card.id} 同口径`);
  }
  if (configRow && scopeKind(cond) !== 'other' && scopeKind(configRow.value) !== 'other' && scopeKind(cond) !== scopeKind(configRow.value)) {
    problems.push(`${card.stage} ${card.id} 与配置 ${configRow.id} 的范围口径不一致`);
  }
  for (const fanCard of fanTableCards) {
    const table = fanCard.tableText || '';
    const row = fanTableRow(table, card.name);
    if (!card.name || !row) continue;
    if ((hasOpenRange(row) || /仅平胡/.test(row)) && scopeKind(cond) === 'structure') {
      problems.push(`${fanCard.stage} K-FAN-01 中「${card.name}」仍按开口或穷举名单书写，与 ${card.id} 结构口径不一致`);
    }
    if (card.name === '门清' && scopeKind(cond) === 'restricted' && exampleTexts.some(text => text.includes('门清') && /大对子/.test(text) && /加番|乘|×|\*/.test(text) && !/不计门清|不加门清/.test(text))) {
      problems.push(`${card.stage} ${card.id} 按名单限制范围，但牌例或验收仍按名单外牌型计该番，须先确认口径`);
    }
  }
}

if (pendingSlots.length) {
  const qFile = path.join(DIFF, 'questions.md');
  const qText = fs.existsSync(qFile) ? fs.readFileSync(qFile, 'utf8') : '';
  for (const p of pendingSlots) {
    if (!qText.includes(p.id)) problems.push(`${p.stage} ${p.id}：「${p.slot}」待确认，但 questions.md 没有点名这张卡`);
  }
}

const ownCardsById = new Map();
for (const st of own) for (const c of st.cards) ownCardsById.set(c.id, c);
const baseCardsById = new Map();
for (const st of baseStages) for (const c of st.cards) baseCardsById.set(c.id, c);
const ownText = own.map(st => st.cards.map(c => c.slots.map(s => s.v).join(' ')).join(' ') + ' ' + (st.config || []).map(r => r.join(' ')).join(' ')).join(' ');
for (const m of new Set([...ownText.matchAll(/\b([A-Z]{1,2}-[A-Z0-9]+-\d{2})\b/g)].map(x => x[1]))) {
  const cited = ownCardsById.get(m) || baseCardsById.get(m);
  const frozenCited = cited ? detectFrozenCard(cited, frozen) : null;
  if (frozenCited) problems.push(`卡内引用了冻结卡「${frozenCited.card.name}」，应写成「按照基座规则${frozenCited.card.name}处理」`);
  else if (!knownIds.has(m)) problems.push(`卡内引用了不存在的 ID：${m}`);
  else if (baseIds.has(m) && !ownIds.has(m)) problems.push(`卡内用编号引用了未写入本玩法的基座卡 ${m}，应写成「按照基座规则${baseNames.get(m) || ''}处理」`);
}

// 隐式章节引用无法被下游机械定位：原文没有写出章节编号，模型照抄后卡片里“第 3 节”这种引用指向不明。
// 要求改成卡 ID（K-FAN-01）或明确写出章节标题。
const implicitSection = /第\s*\d+\s*[节章]|见上文|见下文|见前述|同上所述/g;
for (const st of own) {
  for (const card of st.cards) {
    for (const slot of card.slots) {
      for (const hit of new Set(slot.v.match(implicitSection) || [])) {
        problems.push(`${st.code} ${card.id} 的「${slot.k}」槽有不可解析引用「${hit}」，改成卡 ID 或写出章节标题`);
      }
    }
  }
}

// 配置项被引用情况：没被任何卡片用到的，确认是不是漏标
const cardText = own.map(st => st.cards.map(c => c.slots.map(s => s.v).join(' ')).join(' ')).join(' ');
const usedConfigIds = new Set([...cardText.matchAll(/\b(C-[A-Z][A-Z0-9]*-\d{2})\b/g)].map(m => m[1]));
for (const row of ownConfigs) {
  if (row.id && !usedConfigIds.has(row.id)) warnings.push(`配置项 ${row.id}「${row.item}」没有任何卡片引用它，确认是否漏标或该配置不参与规则`);
}

// 原子点信号
const atoms = [];
const configAtomModules = new Set();
const modDir = path.join(DIFF, 'modules');
if (fs.existsSync(modDir)) {
  for (const file of fs.readdirSync(modDir).filter(f => /^ST-|^超出/.test(f))) {
    const text = fs.readFileSync(path.join(modDir, file), 'utf8');
    for (const m of text.matchAll(/^- \*\*(A\d+)\*\* (.*)$/gm)) {
      const module = file.replace(/\.md$/, '');
      atoms.push({ id: m[1], sentence: m[2], module });
      // 模块稿只保留编号与原句，配置关联也可能只写在 atoms.md 的「关联配置」列
      if (module === 'ST-002-开局前准备' && /C-[A-Z][A-Z0-9]*-\d{2}|待取/.test(m[2])) configAtomModules.add(module);
    }
  }
}
// atoms.md 的关联配置列：模块稿原句里没写配置 ID 时，用这一列认定本阶段有配置差异
const atomsFile = path.join(DIFF, 'atoms.md');
if (fs.existsSync(atomsFile)) {
  for (const line of fs.readFileSync(atomsFile, 'utf8').split(/\r?\n/)) {
    if (!/^\|/.test(line)) continue;
    const cells = line.split('|').slice(1, -1).map(s => s.trim());
    if (cells.some(c => c === '关联配置') && cells.some(c => c === '模块')) continue;
    if (cells.some(c => /ST-002/.test(c)) && cells.some(c => /C-[A-Z][A-Z0-9]*-\d{2}|待取/.test(c))) { configAtomModules.add('ST-002-开局前准备'); break; }
  }
}
const ownSt002 = own.find(st => st.code === 'ST-002');
if (ownSt002 && !ownSt002.configMeta.length && (configAtomModules.size || ownSt002.cards.some(card => /C-[A-Z][A-Z0-9]*-\d{2}/.test(card.slots.map(slot => slot.v).join(' '))))) {
  problems.push('ST-002：存在配置差异但缺少阶段顶层配置表');
}

// 低置信原子点必须在 questions.md 有对应问题（位置或正文含原子点编号）
const lowConf = atoms.filter(a => a.sentence.includes('置信：低'));
if (lowConf.length) {
  const qFile = path.join(DIFF, 'questions.md');
  const qText = fs.existsSync(qFile) ? fs.readFileSync(qFile, 'utf8') : '';
  for (const a of lowConf) {
    if (!qText.includes(a.id)) problems.push(`原子点 ${a.id} 标「置信：低」但 questions.md 没有对应问题，先转入第 5 步生成待澄清问题`);
  }
}

// check.md 的「与基线相同」判定质量：卡型前缀需与原句性质匹配，且必须给出槽名对账依据
const checkFile = path.join(DIFF, 'check.md');
if (fs.existsSync(checkFile) && atoms.length) {
  const atomMap = new Map(atoms.map(a => [a.id, a.sentence]));
  // 原句出现这些词时，只可能是 A/V/I 类界面卡承载
  const UI_WORDS = ['界面表现', '动效', '播放', '显示', '字效', '动画', '按钮', '面板', '文案格式', '挂：', '位置：', '飘分', '高亮'];
  const baseCardPrefix = new Map();
  for (const st of baseStages) for (const c of st.cards) baseCardPrefix.set(c.id, c.id[0]);
  const sameLines = [];
  for (const line of fs.readFileSync(checkFile, 'utf8').split(/\r?\n/)) {
    const m = line.match(/^-\s*(A\d+)\s*[|｜].*与基线相同[：:]\s*([A-Za-z]+-[A-Za-z0-9-]+)(.*)$/);
    if (m) sameLines.push({ atom: m[1], card: m[2], rest: m[3] || '' });
  }
  const byCardCount = new Map();
  for (const s of sameLines) byCardCount.set(s.card, (byCardCount.get(s.card) || 0) + 1);
  // 卡型错配：逐条报（硬错误，说明判定张冠李戴）
  const mismatched = [];
  for (const s of sameLines) {
    const sentence = atomMap.get(s.atom) || '';
    const looksUI = UI_WORDS.some(w => sentence.includes(w));
    const prefix = baseCardPrefix.get(s.card) || s.card[0];
    if (looksUI && !['A', 'V', 'I'].includes(prefix)) mismatched.push(`${s.atom}→${s.card}`);
  }
  if (mismatched.length) {
    problems.push(`check.md 卡型错配 ${mismatched.length} 条：界面表现类原句判给了非 A/V/I 卡（${mismatched.slice(0, 5).join('、')}${mismatched.length > 5 ? ' 等' : ''}）`);
  }
  // 同一基线卡承载过多原子点：按卡汇总报一条，不逐行刷屏
  const heavy = [...byCardCount.entries()].filter(([, n]) => n >= 8).sort((a, b) => b[1] - a[1]);
  if (heavy.length) {
    problems.push(`check.md 有 ${heavy.length} 张基线卡各承接 8 条以上原子点，需逐条写明对得上的槽名与槽值：${heavy.slice(0, 6).map(([c, n]) => `${c}(${n} 条)`).join('、')}${heavy.length > 6 ? ' 等' : ''}`);
  }
  // 「与基线相同」占比过高：提示核对是否漏写差异
  const written = (fs.readFileSync(checkFile, 'utf8').match(/已写入/g) || []).length;
  if (sameLines.length && sameLines.length / (sameLines.length + written) > 0.8) {
    problems.push(`check.md 中「与基线相同」占 ${sameLines.length}/${sameLines.length + written}（超 80%），逐条复核是否把差异误判为相同`);
  }
}

const norm = s => s.replace(/[，。、；：「」（）()【】\s`*|]/g, '');
const ownNorm = norm(ownText);

// 原文的结构名（章节名、表格首列）不是要落卡的文案，不报警
const structNames = new Set();
const indexText = fs.readFileSync(path.join(OWN, 'index.md'), 'utf8');
const srcPath = (indexText.match(/^-\s*需求：`([^`]+)`/m) || [])[1];
if (srcPath) {
  const candidates = [path.join(ROOT, srcPath), path.join(ctx.source, path.basename(srcPath)), path.join(ROOT, 'req', 'source', path.basename(srcPath))];
  const found = candidates.find(p => fs.existsSync(p));
  if (found) {
    for (const line of fs.readFileSync(found, 'utf8').split(/\r?\n/)) {
      if (/^#+\s/.test(line)) structNames.add(norm(line.replace(/^#+\s*/, '')));
      if (/^\|/.test(line)) structNames.add(norm((line.split('|')[1] || '').trim()));
    }
  }
}

const lowScore = [];
for (const a of atoms) {
  if (a.module.startsWith('超出')) continue;
  const s = norm(a.sentence);
  let hit = 0, total = 0;
  for (let i = 0; i + 4 <= s.length; i += 2) { total++; if (ownNorm.includes(s.slice(i, i + 4))) hit++; }
  const rate = total ? hit / total : 1;
  const nums = [...a.sentence.replace(/−/g, '-').matchAll(/\d+/g)].map(m => m[0]);
  const missingNums = nums.filter(n => !new RegExp(`(?<![0-9])${n}(?![0-9])`).test(ownText.replace(/−/g, '-')));
  const quotes = [...a.sentence.matchAll(/「([^」]+)」/g)].map(m => m[1]).filter(q => ![...structNames].some(n => n.includes(norm(q))));
  const missingQuotes = quotes.filter(q => !ownNorm.includes(norm(q)));
  if (missingNums.length) warnings.push(`${a.id} 的数字未落卡：${missingNums.join('、')}（例子中间值可简化，需人工判断）`);
  if (missingQuotes.length) warnings.push(`${a.id} 的引文未落卡：「${missingQuotes.join('」「')}」`);
  if (rate < 0.3) lowScore.push({ ...a, rate: rate.toFixed(2) });
}

const lines = [
  '# 机械检查', '',
  `- 差异库：\`${path.relative(ROOT, OWN).replace(/\\/g, '/')}\``,
  `- 基线链：${dirs.map(d => path.relative(ROOT, d)).join(' → ')}`,
  `- 阶段 ${own.length} 个，卡 ${ownIds.size} 张，配置项 ${ownConfigs.length} 条，原子点 ${atoms.length} 条`,
  '',
  '## 确定性检查', '',
];
if (!problems.length) lines.push('无问题。');
else { lines.push('| 项 | 结论 |', '| --- | --- |', ...problems.map(p => `| ${p.replace(/\|/g, '\\|')} |`)); }
lines.push('', '## 引文告警', '');
lines.push(warnings.length ? warnings.map(w => `- ${w}`).join('\n') : '无。');
lines.push('', '## 低分原子点（需人工确认归属，脚本不作结论）', '');
lines.push(`命中率低于 0.3 的原子点 ${lowScore.length} 条。逐条归属仍由执行者在 check.md 中判定；此处只提示需要重点复核的条目。`, '');
if (lowScore.length) lines.push('| 原子点 | 模块 | 4 字命中率 | 原句 |', '| --- | --- | --- | --- |',
  ...lowScore.map(l => `| ${l.id} | ${l.module} | ${l.rate} | ${l.sentence.replace(/\|/g, '\\|')} |`));
lines.push('');

fs.writeFileSync(path.join(DIFF, 'check-mechanical.md'), lines.join('\n'), 'utf8');

// 基线覆盖矩阵：每张基线卡 沿用/被修改；本玩法新增卡单列
const cov = ['# 基线覆盖矩阵', '',
  `由 check-cards.js 生成。基线链：${dirs.map(d => path.relative(ROOT, d)).join(' → ')}。展平基线卡 ${baseIds.size} 张。`, '',
  '| 基线卡 ID | 名称 | 基线阶段 | 状态 | 本玩法卡 |', '| --- | --- | --- | --- | --- |'];
const baseCards = new Map();
for (const st of baseStages) for (const c of st.cards) baseCards.set(c.id, { name: c.name, stage: st.code });
const modified = new Set();
const addedRows = [];
for (const st of own) for (const c of st.cards) {
  const diff = (c.slots.find(s => s.k === '差异') || {}).v;
  if (diff === '修改') modified.add(c.id);
  else if (diff === '新增') addedRows.push(`| \`${c.id}\` | ${c.name} | ${st.code} |`);
}
for (const id of [...baseCards.keys()].sort()) {
  const info = baseCards.get(id);
  const isMod = modified.has(id);
  cov.push(`| \`${id}\` | ${info.name} | ${info.stage} | ${isMod ? '被修改' : '沿用'} | ${isMod ? '\`' + id + '\`' : '—'} |`);
}
cov.push('', `## 本玩法新增卡（基线无对应）${addedRows.length ? '' : '：无'}`, '');
if (addedRows.length) cov.push('| ID | 名称 | 阶段 |', '| --- | --- | --- |', ...addedRows);
cov.push('');
fs.writeFileSync(path.join(DIFF, 'base-coverage.md'), cov.join('\n'), 'utf8');
console.log(`覆盖矩阵 ${baseIds.size} 张基线卡，本玩法新增卡 ${addedRows.length} 张`);

console.log(`阶段 ${own.length}，卡 ${ownIds.size}，配置项 ${ownConfigs.length}，原子点 ${atoms.length}`);
console.log(`确定性问题 ${problems.length} 条，引文告警 ${warnings.length} 条，低分原子点 ${lowScore.length} 条`);
console.log(`已写入 ${path.relative(ROOT, path.join(DIFF, 'check-mechanical.md'))}`);
if (problems.length) { console.log('\n确定性问题：'); for (const p of problems) console.log('  - ' + p); }

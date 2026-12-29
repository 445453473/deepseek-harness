// 第 1 层：结构完整性。用法：node check-structure.js <基线目录名>
const fs = require('fs');
const path = require('path');
const { ROOT, CARD_ID, CONFIG_ID, slotsFromRules, loadChain, configs, outputDir } = require('./lib');
const name = process.argv[2];
if (!name) throw new Error('缺少基线目录名');
const chain = loadChain(name); const own = chain.at(-1); const errors = [];
const ownIsFull = /^## 类型\s*\r?\n\s*\r?\n全文。/m.test(own.index); const SLOTS = slotsFromRules();
// ST-002 配置表卡（基座格式）：固定回槽，不写差异/基座（差异与基座取值在表的列里）
const CONFIG_CARD_SLOTS = ['取档键', '表', '表里没有的档', '多档同时'];
if (!own.declared.length) errors.push('index.md 缺少阅读顺序中的阶段文件引用');
for (const file of own.declared) if (!fs.existsSync(path.join(own.dir, file))) errors.push(`阅读顺序声明的阶段文件不存在：${file}`);
const ownCards = own.stages.flatMap(stage => stage.cards); const cardIds = new Set();
for (const card of ownCards) { if (!CARD_ID.test(card.id)) errors.push(`${card.stage} 卡 ID 不合法：${card.id}`); if (cardIds.has(card.id)) errors.push(`本库卡 ID 重复：${card.id}`); cardIds.add(card.id); }
const ownConfigs = configs(own.stages); const configIds = new Set();
for (const cfg of ownConfigs) { if (!CONFIG_ID.test(cfg.id)) errors.push(`${cfg.stage} 配置项「${cfg.item || '未命名'}」ID 不合法：${cfg.id || '缺'}`); if (configIds.has(cfg.id)) errors.push(`本库配置 ID 重复：${cfg.id}`); configIds.add(cfg.id); }
for (const stage of own.stages) {
  if (!/^#\s+ST-\d+\s+\S/.test(stage.head)) errors.push(`${stage.file}：首行不是「# ST-00N 阶段名」`);
  for (const card of stage.cards) {
    const expected = card.id === 'K-ROOM-01' ? CONFIG_CARD_SLOTS : SLOTS[card.id[0]]; if (!expected) { errors.push(`${card.stage} ${card.id}：未知卡型`); continue; }
    const schema = ownIsFull && card.id !== 'K-ROOM-01' ? expected.slice(2) : expected; const actual = card.slots.map(slot => slot.key);
    const comparable = actual.at(-1) === '验收' && schema.at(-1) !== '验收' ? actual.slice(0, -1) : actual;
    if (comparable.length !== schema.length || comparable.some((key, index) => key !== schema[index])) errors.push(`${card.stage} ${card.id}：槽顺序不符合 ${card.id[0]} 卡型规范`);
  }
  if (stage.code === 'ST-002') {
    const header = stage.config?.[0]?.join('|').replace(/\s/g, '');
    const expected = ownIsFull ? 'ID|项|取值|作用域|何时生效' : 'ID|项|差异|基座取值|本玩法取值|创房字段/面板|作用域|何时生效';
    if (header !== expected) errors.push(`ST-002 配置表列不是「${expected.replaceAll('|', '｜')}」`);
  }
}
const allCards = chain.flatMap(lib => lib.stages.flatMap(stage => stage.cards)); const allConfigs = configs(chain.flatMap(lib => lib.stages));
const known = new Set([...allCards.map(card => card.id), ...allConfigs.map(cfg => cfg.id)]);
const source = chain.flatMap(lib => lib.stages).map(stage => stage.cards.map(card => card.slots.map(slot => slot.value).join(' ')).join(' ') + ' ' + (stage.config || []).flat().join(' ')).join(' ');
for (const ref of new Set([...source.matchAll(/\b(?:[A-Z]-[A-Z0-9]+-\d{2}|C-[A-Z][A-Z0-9]*-\d{2})\b/g)].map(m => m[0]))) if (!known.has(ref)) errors.push(`基线链引用了不存在的 ID：${ref}`);
const result = { layer: 'structure', baseline: name, chain: chain.map(lib => path.relative(ROOT, lib.dir)), errors };
fs.mkdirSync(outputDir(name), { recursive: true }); fs.writeFileSync(path.join(outputDir(name), 'structure.json'), JSON.stringify(result, null, 2));
console.log(`结构检查：${name}，错误 ${errors.length} 条`); if (errors.length) process.exitCode = 2;

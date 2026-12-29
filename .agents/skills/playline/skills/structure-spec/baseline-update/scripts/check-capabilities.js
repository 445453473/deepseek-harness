// 第 2 层：基础流程能力。用法：node check-capabilities.js <基线目录名>
const fs = require('fs'); const path = require('path');
const { loadChain, contracts, outputDir } = require('./lib');
const name = process.argv[2]; if (!name) throw new Error('缺少基线目录名');
const own = loadChain(name).at(-1); const missing = [];
for (const row of contracts('baseline-contract.md')) {
  const [id, stageCode, title, typesText, wordsText] = row;
  const stage = own.stages.find(stage => stage.code === stageCode); const types = typesText.split('/').map(x => x.trim()); const words = wordsText.split('/').map(x => x.trim());
  const configHit = types.includes('配置') && Boolean(stage?.config?.length);
  const cardHit = (stage?.cards || []).some(card => types.includes(card.id[0]) && words.some(word => `${card.name} ${card.slots.map(slot => slot.value).join(' ')}`.includes(word)));
  if (!configHit && !cardHit) missing.push({ id, stage: stageCode, name: title, types, words });
}
const result = { layer: 'capabilities', baseline: name, missing };
fs.mkdirSync(outputDir(name), { recursive: true }); fs.writeFileSync(path.join(outputDir(name), 'capabilities.json'), JSON.stringify(result, null, 2));
console.log(`基础流程能力检查：${name}，缺失 ${missing.length} 条`); if (missing.length) process.exitCode = 2;

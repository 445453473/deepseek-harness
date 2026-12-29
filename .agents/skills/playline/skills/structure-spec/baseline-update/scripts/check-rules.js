// 第 3 层：细粒度业务规则。用法：node check-rules.js <基线目录名>
const fs = require('fs'); const path = require('path');
const { loadChain, contracts, outputDir } = require('./lib');
const name = process.argv[2]; if (!name) throw new Error('缺少基线目录名');
const chain = loadChain(name); const own = chain.at(-1); const allCards = chain.flatMap(lib => lib.stages.flatMap(stage => stage.cards));
const missing = []; const misplaced = [];
for (const row of contracts('rule-contract.md')) {
  const [id, stage, cardId, title, detail] = row;
  const card = allCards.find(card => card.id === cardId);
  if (!card) missing.push({ id, stage, cardId, name: title, detail });
  else if (card.stage !== stage) misplaced.push({ id, cardId, expectedStage: stage, actualStage: card.stage, name: title });
}
const result = { layer: 'rules', baseline: name, missing, misplaced };
fs.mkdirSync(outputDir(name), { recursive: true }); fs.writeFileSync(path.join(outputDir(name), 'rules.json'), JSON.stringify(result, null, 2));
console.log(`细粒度业务规则检查：${name}，缺失 ${missing.length} 条，阶段错位 ${misplaced.length} 条`); if (missing.length || misplaced.length) process.exitCode = 2;

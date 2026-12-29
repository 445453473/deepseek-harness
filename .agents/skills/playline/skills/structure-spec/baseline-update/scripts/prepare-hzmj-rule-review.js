// 准备 hzmj 固化基准的逐条审查工作目录。
// 用法：node prepare-hzmj-rule-review.js <基线目录名>
// 本脚本不判定 pass/missing；它固定检查点和目标快照，供 agent 严格逐条产出 verdicts/questions。
const fs = require('fs');
const path = require('path');
const { ROOT, loadChain, outputDir } = require('./lib');
const name = process.argv[2];
if (!name) throw new Error('缺少基线目录名');
const manifest = path.join(__dirname, '..', 'references', 'rule-baselines', 'hzmj', 'checkpoints', 'manifest.json');
if (!fs.existsSync(manifest)) throw new Error('缺少 hzmj 检查点清单，先运行 extract-hzmj-checkpoints.js');
const checkpoints = JSON.parse(fs.readFileSync(manifest, 'utf8'));
const chain = loadChain(name);
const target = chain.map(lib => ({ directory: path.relative(ROOT, lib.dir), index: lib.index, stages: lib.stages }));
const dir = path.join(outputDir(name), 'hzmj-rule-review');
fs.mkdirSync(dir, { recursive: true });
fs.writeFileSync(path.join(dir, 'checkpoints.json'), JSON.stringify(checkpoints, null, 2), 'utf8');
fs.writeFileSync(path.join(dir, 'target-baseline.json'), JSON.stringify({ baseline: name, chain: target.map(x => x.directory), target }, null, 2), 'utf8');
const state = { baseline: name, total: checkpoints.count, status: 'pending', checked: 0, pass: 0, missing: 0, incomplete: 0, partial: 0, conflict: 0, ambiguous: 0, na: 0, unverified: checkpoints.count };
fs.writeFileSync(path.join(dir, 'stats.json'), JSON.stringify(state, null, 2), 'utf8');
fs.writeFileSync(path.join(dir, 'README.md'), `# hzmj 基准逐条审查\n\n- 基线：\`${name}\`\n- 固化检查点：${checkpoints.count} 条\n- 检查点：\`checkpoints.json\`\n- 基线快照：\`target-baseline.json\`\n- 判定产物：\`verdicts.json\`\n- 基线维护问题：\`questions.md\`\n\n每条检查点必须产生一个 verdict：pass / missing / incomplete / partial / conflict / ambiguous / na。na 必须写玩法范围理由。所有 non-pass（除有明确范围理由的 na）均要进入 questions.md，不得静默略过。\n`, 'utf8');
console.log(`已准备 ${name} 的 hzmj 规则审查：${checkpoints.count} 条`);
console.log(`目录：${path.relative(ROOT, dir)}`);

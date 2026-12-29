// 原子点语义漏项筛查：检查“章节已拆但关键关系没有被原文明确覆盖”的候选。
// 用法：node skills/structure-spec/structure-diff/scripts/check-atom-completeness.js <玩法名>
// 不决定业务答案、不写 questions.md；候选必须由第 5 步转为问题或明确登记不问理由。
const fs = require('fs');
const path = require('path');

// 否定表述表示「没有杠分规则」，不能当成肯定性杠分规则去追问付款方。
// 覆盖：不计杠分 / 不单独计杠分 / 均不单独计杠分 / 不计胡牌分也不产生杠分流水 / 没有杠分公式 / 无杠分。
function stripNegatedKong(text) {
  return String(text || '')
    .replace(/(?:不|未|无|没有|不再|均不)[^。；;，,\n]{0,12}杠分/g, '')
    .replace(/没有杠分公式?/g, '')
    .replace(/无杠分公式?/g, '');
}

function buildCandidates(source, atomRows) {
  const candidates = [];
  function has(pattern) { return pattern.test(source); }
  function related(pattern) { return atomRows.filter(atom => pattern.test(atom.text)).map(atom => atom.id); }
  function add(id, title, location, question, options, reason) {
    candidates.push({ id, title, location, question, options, reason });
  }

  // 杠分与点炮都出现，但没有一句明确规定「点炮场景下的杠分由谁支付」。
  // 仅有「点炮胡沿用胡牌赔付，杠分按下文自摸条款」不算明确，正是需要确认的歧义。
  // 原文明确「不计杠分 / 没有杠分公式 / 不产生杠分流水」时不算存在杠分规则，必须先剔除否定表述。
  // 「补杠分别」「抢杠分别」里的「杠分」是跨词巧合，不是杠分规则，需排除前面是这些字的命中。
  const KONG_RULE = /(?:^|[^补抢暗直多开])杠分|每杠.{0,4}分/;
  const kongAtoms = atomRows
    .filter(atom => KONG_RULE.test(stripNegatedKong(atom.text)))
    .map(atom => atom.id);
  const discardAtoms = related(/点炮|放铳|吃胡/);
  // 只有原文明确把“点炮/放铳”“杠分”“付款方”连在一起才算已经说明；
  // 「点炮胡沿用胡牌赔付，杠分按自摸条款」仍是歧义，必须提问。
  const discardKongPayer = /(?:点炮|放铳|吃胡).{0,300}(?:放铳者|其余三家|三家各付|一人付).{0,300}(?:每杠|杠分)|(?:每杠|杠分).{0,300}(?:放铳者|其余三家|三家各付|一人付).{0,300}(?:点炮|放铳|吃胡)/;
  if (kongAtoms.length && discardAtoms.length && !has(discardKongPayer)) {
    add('AC-01', '点炮胡的杠分付款方', `${kongAtoms.join('、')}；${discardAtoms.join('、')}`, '点炮胡时，赢家本小局成立的杠分由谁支付？', '放铳者一人支付 / 其余三家各付', '原文同时出现肯定性的杠分规则和点炮/放铳，但没有说明两者的付款关系。');
  }

  // 吃禁手和财神都出现，但未说明同牌面时的优先级：不能默认财神豁免或禁打。
  const eatBanAtoms = related(/吃禁手|禁打/);
  const wildAtoms = related(/财神|白板|有财/);
  if (eatBanAtoms.length && wildAtoms.length && !has(/(?:吃禁手|禁打).{0,40}(?:财神|白板)|(?:财神|白板).{0,40}(?:吃禁手|禁打)/)) {
    add('AC-02', '吃禁手与财神同牌面', `${eatBanAtoms.join('、')}；${wildAtoms.join('、')}`, '吃禁手的禁打牌面与手中财神实际牌面相同时，这张财神是否仍可打出？', '沿用基线 财神可打 / 修改基线 财神也禁打', '原文分别定义禁打和财神，但没有定义两者重合时的优先级。');
  }

  // 变体基线声明为杭州麻将时，三摊承包和碰禁手若原文未提，属于高风险继承项。
  const hzmjBase = /杭州麻将.*基线|杭麻.*基底|杭州核心/.test(source);
  if (hzmjBase && !/三摊承包|碰算摊/.test(source)) {
    add('AC-03', '三摊承包是否沿用', '原文基线声明及算分章节', '杭州好友房默认开启的三摊承包，当前玩法是否沿用？', '本玩法不适用 / 沿用基线', '选中杭州麻将为基线，但原文没有出现三摊承包或碰算摊，且它会改变付款方。');
  }
  if (hzmjBase && !/碰禁手|碰后禁打/.test(source) && /吃禁手/.test(source)) {
    add('AC-04', '碰后禁打是否沿用', `${eatBanAtoms.join('、') || '吃禁手章节'}`, '杭州好友房默认开启的碰后禁打，当前玩法是否沿用？', '沿用基线 / 本玩法不适用', '原文只定义吃禁手，未说明是否保留杭州基线的碰禁手。');
  }

  // 范围词「含/包括/等」与牌例或规则说明范围不一致：不在这里裁定举例还是穷举。
  const rangeHits = detectRangeConflicts(source, atomRows);
  if (rangeHits.length) {
    const names = [...new Set(rangeHits.map(item => item.ruleName))];
    const locations = [...new Set(rangeHits.flatMap(item => item.atomIds))];
    add(
      'AC-05',
      '范围词与牌例或说明是否同口径',
      `${locations.join('、') || '原文范围描述'}；${names.join('、')}`,
      `${names.join('、')} 的适用范围是举例还是穷举？牌例或规则说明与「含 / 包括 / 等」不一致时，以哪一口径为准？`,
      '按主规则穷举 / 按牌例和说明的实际范围',
      '原文用「含 / 包括 / 等」描述适用范围，同时又有更宽或更窄的牌例、规则说明。'
    );
  }

  // 门清等另加番与其他可同时成立的番型未写叠加。
  const overlayMiss = detectOverlayGaps(source);
  if (overlayMiss.length) {
    add(
      'AC-06',
      '另加番叠加关系',
      overlayMiss.join('、'),
      `门清与${overlayMiss.join('、')}同时可能成立时，是否另计门清？`,
      '可叠加 / 该组合不计门清',
      '原文分别定义了门清和其他可同时自摸成立的番型，但没有写并存或互斥。'
    );
  }

  return candidates;
}

const RANGE_LIST = /(?<![不未])(?:含|包括)[^。；\n]{0,24}(?:及|和|与)|等特定|等牌型|等相关/;
const RULE_NAMES = ['门清', '全求人', '四归一', '报听', '一条龙', '清一色', '字一色', '杠上花', '杠上炮', '天地胡', '天胡', '地胡', '十老头', '查叫'];
const TYPE_NAMES = ['平胡', '大对子', '小七对', '七对', '龙爪背', '龙背爪', '字一色', '清一色', '大胡'];
const OVERLAY_PARTNERS = ['字一色', '清一色', '大对子', '一条龙', '报听', '杠上花', '四归一'];

function topicsIn(text, names) {
  return names.filter(name => String(text || '').includes(name));
}

function relatedAtomIds(atomRows, names) {
  return atomRows.filter(atom => names.some(name => atom.text.includes(name))).map(atom => atom.id);
}

function detectRangeConflicts(source, atomRows) {
  const lines = String(source || '').split(/\r?\n/);
  const hits = [];
  for (const line of lines) {
    if (!RANGE_LIST.test(line)) continue;
    const ruleNames = topicsIn(line, RULE_NAMES);
    const typeNames = topicsIn(line, TYPE_NAMES);
    // 只把番型/牌型范围词当候选，避免「含边卡绝张」「不含杠分和买点」误报。
    if (!typeNames.length) continue;
    const ruleName = ruleNames[0] || typeNames[0];
    const relatedLines = lines.filter(other => other !== line && (other.includes(ruleName) || ruleNames.some(name => other.includes(name))));
    const unrestricted = relatedLines.some(other => !RANGE_LIST.test(other) && /加\s*\d+\s*番|自摸|成立|计/.test(other));
    const extraType = relatedLines.some(other => TYPE_NAMES.some(type => other.includes(type) && !line.includes(type) && type !== ruleName));
    if (unrestricted || extraType) {
      hits.push({
        ruleName,
        atomIds: relatedAtomIds(atomRows, [ruleName, ...typeNames]),
      });
    }
  }
  return hits;
}

function stackingExplained(source, left, right) {
  return String(source || '').split(/\r?\n/).some(line => {
    if (!line.includes(left) || !line.includes(right)) return false;
    // 「关门清」只表示开关关闭，不算已经写清叠加关系。
    if (new RegExp(`关${left}|关${right}`).test(line) && !/不计|不另计|互斥|可与|另计|叠加|并存/.test(line)) return false;
    return /加|叠|另计|并存|同时|可与|乘|＋|\+|×|保留|不计|不另计|互斥/.test(line);
  });
}

function detectOverlayGaps(source) {
  const text = String(source || '');
  if (!text.includes('门清')) return [];
  return OVERLAY_PARTNERS.filter(name => text.includes(name) && !stackingExplained(text, '门清', name));
}

const ROOT = process.cwd();
const game = process.argv[2];
if (!game) throw new Error('缺少玩法目录名');
const workspace = process.cwd();
const xcContext = require('./lib/xc-context');
const { diff } = xcContext.paths(workspace, game);
const sourceDir = xcContext.ensureVariantSource(workspace, game);
const sourceFile = ['requirement.md', 'requirement.txt'].map(file => path.join(sourceDir, file)).find(fs.existsSync);
const atomsFile = path.join(diff, 'atoms.md');
const output = path.join(diff, 'atom-completeness.md');
if (!sourceFile) throw new Error(`找不到 ${path.join(sourceDir, 'requirement.md')} 或 requirement.txt\n当前 cwd：${workspace}\n请从工作区根调用。`);
if (!fs.existsSync(atomsFile)) {
  throw new Error(`找不到 ${atomsFile}\n当前 cwd：${workspace}\n玩法参数：${game}\n请确认：（1）atoms.md 已由第 2 步写完（文件不存在就不要跑本脚本）；（2）gameId 与玩法名参数正确；（3）从工作区根调用。`);
}

const source = fs.readFileSync(sourceFile, 'utf8');
const atomRows = [...fs.readFileSync(atomsFile, 'utf8').matchAll(/^\|\s*(A\d+)\s*\|\s*(.*?)\s*\|/gm)]
  .map(match => ({ id: match[1], text: match[2] }));
const candidates = buildCandidates(source, atomRows);

const lines = [
  '# 原子点语义漏项筛查', '',
  `- 原文：\`${path.relative(workspace, sourceFile).replace(/\\/g, '/')}\``,
  `- 原子点：\`${path.relative(workspace, atomsFile).replace(/\\/g, '/')}\``,
  '- 规则：本报告只列需人工裁决的候选，不给业务答案；每条候选必须转为 questions.md 问题，或在本报告「处理记录」说明为何不问。', '',
  '## 待确认候选', '',
  ...(candidates.length ? ['| 候选 ID | 标题 | 位置 | 反问 | 选项 | 触发依据 |', '| --- | --- | --- | --- | --- | --- |', ...candidates.map(item => `| ${item.id} | ${item.title} | ${item.location} | ${item.question} | ${item.options} | ${item.reason} |`)] : ['无。']), '',
  '## 处理记录', '',
  '| 候选 ID | 处理 | Q 编号或不问理由 |', '| --- | --- | --- |', '',
];
fs.writeFileSync(output, lines.join('\n'), 'utf8');
console.log(`原子点语义筛查：候选 ${candidates.length} 条`);
console.log(`报告：${path.relative(workspace, output)}`);

// 范围出局预筛：按 rules.md 排除清单关键词、冻结卡功能语义与沿用表述复判 modules/超出范围.md 每段是否该直接出局，
// 并核对范围确认是否合并为一题、出局标注是否写了覆盖关系、待澄清是否与范围确认重复。只写报告，不改产物。
// 用法：node skills/structure-spec/structure-diff/scripts/check-scope-exempt.js <玩法名>
const fs = require('fs');
const path = require('path');

const game = process.argv[2];
if (!game) throw new Error('缺少玩法目录名');
const workspace = process.cwd();
const { paths } = require('./lib/xc-context');
const { loadFrozenCards, detectFrozenText } = require('./lib/frozen-cards');
const diff = paths(workspace, game).diff;
const frozen = loadFrozenCards();
const scopeFile = path.join(diff, 'modules', '超出范围.md');
const questionsFile = path.join(diff, 'questions.md');
const reportFile = path.join(diff, 'scope-exempt.md');
if (!fs.existsSync(scopeFile)) {
  console.log('没有 modules/超出范围.md，无需范围出局预筛');
  process.exit(0);
}

/*
 * check-scope-exempt 的判定流程

 sections()            读 超出范围.md：每个二级标题一段，收集标题、出局标注、原子点原句
 questions()           读 questions.md：类别 + 位置，找出范围确认与待澄清各覆盖了哪些段 / 哪些原子点
 逐段复判
		 ├─> 清单命中   每句都命中排除清单关键词（重连 / 托管 / 回放 / 解散 …）
		 ├─> 冻结卡     每句都按功能语义落在冻结卡内
		 ├─> 沿用表述   每句都写了沿用 / 交给 / 通用模块 / 好友房
		 ├─> 该出局     = 清单命中 或 冻结卡 或 沿用表述
		 └─> 疑似本玩法 含数值或【按钮】，出局时标注必须写覆盖关系
 问题清单
		 ├─> 该出局却反问（无疑似本玩法内容）
		 ├─> 既未出局也未反问
		 ├─> 出局标注缺覆盖关系 / 依据不足
		 ├─> 范围确认未合并为一题
		 └─> 待澄清与范围确认重复
 */

// 排除清单关键词：rules.md「范围」节点名的能力及其同义表述；阈值是初值，误报时增删词条不改逻辑
const LIST = [
  ['重连', /重连|断线|掉线|重新连接/],
  ['托管', /托管|自动摸打|自动出牌/],
  ['战绩回放', /回放|回看|战绩|分享/],
  ['超时解散', /解散/],
  ['换座', /换座|换位|换桌/],
  ['少人开局', /少人|不足\s*4\s*人/],
  ['个人信息', /个人信息|头像框|昵称/],
  ['请神', /请神/],
  ['洗牌道具', /洗牌道具|洗牌卡/],
  ['做牌', /做牌/],
  ['聊天', /聊天|表情|快捷语/],
  ['包厢和框架', /包厢|房间号|招募|创房入口|好友房框架|菜单/],
];
// 沿用表述：原句把能力交给通用模块 / 好友房 / 框架
const DELEGATED = /沿用|交给|由.{0,8}(通用|好友房|框架)|通用(模块|流程|演出|基底|选组|刷新|入账|座位|提示|口径)|好友房(通用|基底|规则|框架)|框架/;
// 疑似本玩法内容：数值或【按钮】；命中时出局标注必须写明被哪条范围内原子点覆盖
const VARIANT = /\d|【[^】]+】/;

function sections() {
  const out = [];
  let current = null;
  for (const raw of fs.readFileSync(scopeFile, 'utf8').split(/\r?\n/)) {
    const heading = raw.match(/^##\s+(.+?)\s*$/);
    if (heading) {
      current = { title: heading[1], annotation: '', atoms: [] };
      out.push(current);
      continue;
    }
    if (!current) continue;
    if (/直接出局/.test(raw)) current.annotation = raw.trim();
    const item = raw.match(/^\s*-\s*\*\*(A\d+)\*\*\s*(?:〔[^〕]*〕)?\s*(.*)$/) || raw.match(/^\|\s*(A\d+)\s*\|\s*(?:〔[^〕]*〕)?\s*(.*?)\s*\|/);
    if (item) current.atoms.push({ id: item[1], quote: item[2].trim() });
  }
  return out;
}

function questions() {
  if (!fs.existsSync(questionsFile)) return [];
  const value = (block, label) => block.match(new RegExp(`^\\s*-\\s*(?:\\*\\*)?${label}(?:\\*\\*)?[:：]\\s*(.+)$`, 'm'))?.[1].trim() || '';
  // 标题行与编号之间只吃空格制表符：有的模型写成「### Q-01」换行直接跟「- 类别：」，\s* 会把下一行当成标题
  return [...fs.readFileSync(questionsFile, 'utf8').matchAll(/^#{2,6}[ \t]+(Q-\d+)[ \t]*.*?[ \t]*$([\s\S]*?)(?=^#{2,6}[ \t]+Q-\d+\b|(?![\s\S]))/gm)]
    .map(match => ({ id: match[1], kind: value(match[2], '类别'), location: value(match[2], '位置') }));
}

const items = sections();
const asked = questions().filter(question => question.kind === '范围确认');
const clarified = questions().filter(question => question.kind === '待澄清');
// 位置里的段落标题按边界匹配：「X-回看」是「X-回看规则项」的前缀，不能因为后者被反问就算前者也被反问
const askedIn = (location, title) => {
  for (let index = location.indexOf(title); index >= 0; index = location.indexOf(title, index + 1)) {
    const next = location[index + title.length] || '';
    if (!next || /[\s（(、/;；,，]/.test(next)) return true;
  }
  return false;
};
const problems = [];
const rows = items.map(section => {
  const quotes = section.atoms.map(atom => atom.quote);
  // 表格子行常把能力词（重连 / 回看）写在段落标题而不是每句里，标题命中清单也算清单命中
  const list = quotes.length > 0 && (LIST.some(([, pattern]) => pattern.test(section.title)) || quotes.every(quote => LIST.some(([, pattern]) => pattern.test(quote))));
  const frozenHit = quotes.length > 0 && quotes.every(quote => detectFrozenText(quote, frozen));
  const delegated = quotes.length > 0 && quotes.every(quote => DELEGATED.test(quote));
  const variant = quotes.some(quote => VARIANT.test(quote));
  const annotated = Boolean(section.annotation);
  const covered = /A\d+/.test(section.annotation);
  const question = asked.find(item => askedIn(item.location, section.title));
  const state = question ? `反问 ${question.id}` : annotated ? '已标注出局' : '未处理';
  // 该出局却拿去反问：没有任何疑似本玩法内容时，反问只是噪音
  if (list || delegated || frozenHit) {
    if (question && !variant) problems.push([section.title, '该直接出局却反问（清单、冻结卡与沿用表述均无本玩法内容）']);
    if (!question && !annotated) problems.push([section.title, '该直接出局却未标注']);
  } else if (!question && !annotated) {
    problems.push([section.title, '既未出局也未反问']);
  }
  if (annotated) {
    if (variant && !covered) problems.push([section.title, '出局标注含本玩法内容却未写覆盖关系']);
    if (!list && !delegated && !frozenHit && !covered) problems.push([section.title, '出局依据不足且未写覆盖关系']);
  }
  if (question) {
    for (const atom of section.atoms) {
      if (clarified.some(item => item.location.includes(atom.id))) problems.push([section.title, `原子点 ${atom.id} 同时出现在待澄清里`]);
    }
  }
  return { title: section.title, count: section.atoms.length, list, frozenHit, delegated, variant, state };
});
if (asked.length > 1) problems.push(['questions.md', `范围确认有 ${asked.length} 条，应合并为一题`]);

const lines = [
  '# 范围出局预筛', '',
  `- 超出范围：\`${path.relative(workspace, path.join(diff, 'modules', '超出范围.md')).replace(/\\/g, '/')}\`（${items.length} 段，${items.reduce((sum, item) => sum + item.atoms.length, 0)} 条原子点）`,
  `- 范围确认问题 ${asked.length} 条；待澄清问题 ${clarified.length} 条。`,
  '- 口径：每句都命中排除清单关键词记「清单」，每句都按功能语义落在冻结卡内记「冻结卡」，每句都有沿用表述记「沿用」，任一成立即该直接出局；含数值或【按钮】记「疑似本玩法」，出局标注必须写明被哪条范围内原子点覆盖。', '',
  '## 逐段判定', '',
  '| 段落 | 原子点 | 清单 | 冻结卡 | 沿用 | 疑似本玩法 | 现状 |', '| --- | --- | --- | --- | --- | --- | --- |',
  ...rows.map(row => `| ${row.title.replace(/\|/g, '\\|')} | ${row.count} | ${row.list ? '是' : ''} | ${row.frozenHit ? '是' : ''} | ${row.delegated ? '是' : ''} | ${row.variant ? '是' : ''} | ${row.state} |`), '',
  '## 问题（必须处理后才能继续）', '',
  '| 位置 | 问题 |', '| --- | --- |',
  ...problems.map(([where, what]) => `| ${where.replace(/\|/g, '\\|')} | ${what} |`), '',
  problems.length ? '' : '无。', '',
];
fs.mkdirSync(diff, { recursive: true });
fs.writeFileSync(reportFile, lines.join('\n'), 'utf8');
console.log(`范围出局预筛：${items.length} 段，该直接出局 ${rows.filter(row => row.list || row.delegated || row.frozenHit).length} 段，问题 ${problems.length} 条`);
console.log(`报告：${path.relative(workspace, reportFile)}`);
if (problems.length) process.exitCode = 2;

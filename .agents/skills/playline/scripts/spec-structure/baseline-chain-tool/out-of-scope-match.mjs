// 范围外匹配库（R4）：范围外按「功能范围」定义，不按卡片 ID。
//
// 为什么不能按 ID：卡 ID 会变——不同库有同名 ID（实测两库 21 条）、Agent 重写卡时可能换 ID、
// 同一条规则在不同任务里可能落在不同卡上。按 ID 排除必然漏。
// 所以定义的是「主题范围」：给一组关键词，任何卡只要卡名或槽位内容命中，就视为范围外、不施工。
//
// 清单格式（knowledge/规则检查/out-of-scope.json）：
//   {
//     "version": 2,
//     "rules": [
//       { "id": "SCOPE-001", "name": "胜负底板",
//         "stages": ["小结算"],                       // 阶段范围（按阶段**名称**匹配，不用 ST 编号）
//         "keywords": ["胜负底板"],                   // 内容关键词（卡名 / 槽位）
//         "matchName": true, "matchSlots": true,
//         "diffs": ["修改", "新增"],                   // 差异类型过滤
//         "reason": "基座无此底板，本期不做", "at": "...", "enabled": true }
//     ]
//   }
// 兼容旧格式：{ "库名|卡ID": { outOfScope: true, reason, at } } 会被当成「精确规则」读入（matchCards）。
//
// 匹配语义：一条规则命中 = 卡名或任一槽位内容包含任一关键词（大小写不敏感）。
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

/** 读清单：任务快照优先，回退 knowledge 根 */
export function readScopeFile({ workspace, knowledgeRoot }) {
  const candidates = [];
  if (workspace) {
    try {
      const info = JSON.parse(fs.readFileSync(path.join(workspace, 'req', 'xc_spce_info.json'), 'utf8'));
      const profile = String(info.project_profile || '').trim();
      if (profile) candidates.push(path.join(workspace, 'packs', profile, 'specs', '规则检查', 'out-of-scope.json'));
    } catch { /* 身份缺失时继续用调用方传入的 knowledgeRoot */ }
  }
  if (knowledgeRoot) candidates.push(path.join(knowledgeRoot, '规则检查', 'out-of-scope.json'));
  for (const file of candidates) {
    if (!fs.existsSync(file)) continue;
    try { return { file, raw: JSON.parse(fs.readFileSync(file, 'utf8')) }; }
    catch { /* 坏文件跳过，避免整个流程失败 */ }
  }
  return { file: null, raw: null };
}

/** 归一化清单为 { rules: [...], cards: [...] }（cards 是旧格式的精确条目） */
export function normalizeScope(raw) {
  const rules = [];
  const cards = [];
  if (!raw || typeof raw !== 'object') return { rules, cards };
  if (Array.isArray(raw.rules)) {
    for (const rule of raw.rules) {
      if (!rule || rule.enabled === false) continue;
      const keywords = (rule.keywords || []).map(k => String(k).trim()).filter(Boolean);
      if (!keywords.length) continue;
      rules.push({
        id: rule.id || `SCOPE-${rules.length + 1}`,
        name: rule.name || keywords[0],
        keywords,
        // 阶段范围：按阶段名称模糊匹配（如「小结算」），新玩法换了 ST 编号也照样命中
        stages: (rule.stages || []).map(s => String(s).trim()).filter(Boolean),
        matchName: rule.matchName !== false,
        matchSlots: rule.matchSlots !== false,
        // 差异类型过滤：默认只拦「修改 / 新增」——删除不需要施工，改了也没东西可做
        diffs: Array.isArray(rule.diffs) && rule.diffs.length ? rule.diffs.map(String) : ['修改', '新增'],
        reason: rule.reason || '',
        at: rule.at || null,
        enabled: true,
      });
    }
  }
  // 旧格式：key 为「库|卡ID」
  for (const [key, entry] of Object.entries(raw)) {
    if (key === 'version' || key === 'rules') continue;
    if (entry?.outOfScope !== true) continue;
    const [library, cardId] = key.split('|');
    if (!library || !cardId) continue;
    cards.push({ key, library, cardId, reason: entry.reason || '', at: entry.at || null });
  }
  return { rules, cards };
}

const textOf = value => (typeof value === 'string' ? value : value == null ? '' : String(value));

/**
 * 判断一张卡是否命中范围外。
 * @param {{ id: string, name: string, slots: Record<string, string>, library?: string }} card
 * @returns {null | { rule: object, hits: string[] }} 命中返回规则与命中关键词；未命中返回 null
 */
export function matchCard(card, scope) {
  const name = textOf(card.name);
  const slotText = Object.values(card.slots || {}).map(textOf).join('\n');
  // 阶段名：优先 stageName，否则从 stage（可能是「ST-009 小结算」或仅编号）剥掉编号。
  // 规则按阶段**名称**匹配（如「小结算」），新玩法换了 ST 编号也照样命中。
  const stageRaw = textOf(card.stageName || card.stage || '');
  const stageName = stageRaw.replace(/^ST-\d+\s*/, '');
  const diff = textOf((card.slots || {})['差异'] || card.diff || '');
  for (const rule of scope.rules) {
    // ① 阶段范围：配了就必须命中，避免在别的阶段误伤
    if ((rule.stages || []).length && !rule.stages.some(s => stageName.includes(s))) continue;
    // ② 差异类型过滤：默认只拦 修改/新增（删除不需要施工）
    const diffs = rule.diffs || [];
    if (diffs.length && diff && !diffs.includes(diff)) continue;
    // ③ 内容关键词：卡名或槽位
    const hits = [];
    for (const keyword of rule.keywords) {
      const needle = keyword.toLowerCase();
      if (rule.matchName && name.toLowerCase().includes(needle)) hits.push(`卡名含「${keyword}」`);
      else if (rule.matchSlots && slotText.toLowerCase().includes(needle)) hits.push(`槽位含「${keyword}」`);
    }
    if (hits.length) {
      const where = (rule.stages || []).length ? `阶段「${stageName}」` : '任意阶段';
      return { rule, hits: [`${where} · ${hits.join('、')}`] };
    }
  }
  // 旧格式精确条目作为兜底
  for (const item of scope.cards) {
    if (card.library && item.library !== card.library) continue;
    if (item.cardId === card.id) return { rule: { id: item.key, name: item.cardId, keywords: [item.cardId], reason: item.reason, at: item.at, exact: true }, hits: ['按卡片 ID 精确匹配'] };
  }
  return null;
}

/** 一组卡里命中范围外的（给面板预览与剔除链路共用，保证口径一致） */
export function filterOutOfScope(cards, scope) {
  const hits = [];
  for (const card of cards) {
    const match = matchCard(card, scope);
    if (match) hits.push({ card, ...match });
  }
  return hits;
}

/** 便捷入口：直接按环境变量读清单并归一化 */
export function loadScope({ workspace = process.env.XC_WORKSPACE, knowledgeRoot = process.env.XC_KNOWLEDGE_ROOT } = {}) {
  const { file, raw } = readScopeFile({ workspace, knowledgeRoot });
  return { file, ...normalizeScope(raw) };
}

// 命令行自测：node out-of-scope-match.mjs <清单路径> <卡名> [槽位内容...]
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const [scopeFile, name, ...slots] = process.argv.slice(2);
  if (!scopeFile || !name) {
    console.error('用法：node out-of-scope-match.mjs <清单路径> <卡名> [槽位内容...]');
    process.exit(2);
  }
  const raw = JSON.parse(fs.readFileSync(scopeFile, 'utf8'));
  const scope = normalizeScope(raw);
  const match = matchCard({ id: 'TEST', name, slots: Object.fromEntries(slots.map((v, i) => [`槽${i + 1}`, v])) }, scope);
  console.log(JSON.stringify({ rules: scope.rules.length, exactCards: scope.cards.length, matched: match }, null, 2));
}

// 差异报告生成器：多层基线递归展平 + 差异/完整双视图单页 HTML
// 用法：node skills/structure-spec/structure-diff/scripts/build-preview.js <玩法目录名>
//
// 规则准绳（预览脚本改动必须与差异结构化规则一致）：
// 1. 差异视图：只收「修改/新增」卡，「沿用」不出现；展平后基座不存在的「修改」改按「新增」展示并标「基座无此 ID」。
// 2. 完整视图：沿各层 index.md 声明的父基线递归展平到全文基线，每层只同 ID「修改」覆盖、「新增」加卡；
//    阶段按编号升序，阅读顺序只决定差异视图的阶段排列。
// 3. 合并：差异槽值非「原文未写」才覆盖基座；该 ID 在基座其他阶段时移入差异卡所在阶段；
//    「新增」插阶段末尾，「原文未写」槽保留显示；基座有而差异未点名的卡保留。
// 4. 输出单文件 run/<gameId>/spec-structure/preview.html，样式脚本内联；末尾自检（无沿用标签、差异卡数不大于完整卡数、
//    差异库卡 ID 全部进入完整视图、无「标修改但基线无同 ID」退化），不过即报错不输出半成品。
const fs = require('fs');
const path = require('path');

const ROOT = process.cwd();
const { paths, displaySt, knowledgeRoot, resolveKnowledgeLib } = require('./lib/xc-context');
const KNOW = knowledgeRoot();

// ---------- 解析 ----------
function parseLib(dir) {
  const indexPath = path.join(dir, 'index.md');
  const indexText = fs.readFileSync(indexPath, 'utf8');
  const title = indexText.split('\n')[0].replace(/^#\s*/, '').trim();
  // 父基线：新元数据「- 父基线：knowledge/X/」优先，旧「## 基线」下的「- 目录：`knowledge/X/`」兼容
  const metaParent = (indexText.match(/^[-*]\s*(?:\*\*)?父基线(?:\*\*)?\s*[：:]\s*`?knowledge\/([^/`\s]+)\/?`?/m) || [])[1];
  const legacyDir = (indexText.match(/^-\s*目录：`([^`]+)`/m) || [])[1] || null;
  const legacyName = legacyDir ? legacyDir.replace(/^knowledge\//, '').replace(/\/$/, '') : '';
  const ownName = path.basename(dir);
  // 变体差异库的「## 基线 · 目录」才是直接基线；无目录行的回同步基座库退到元数据「父基线」
  const baseDir = legacyName && legacyName !== ownName ? legacyDir : (metaParent ? `knowledge/${metaParent}/` : null);
  const order = [];
  const orderBlock = (indexText.split('## 阅读顺序')[1] || '').split('\n## ')[0];
  for (const m of orderBlock.matchAll(/`(ST-\d+)-\S*?\.md`/g)) order.push(m[1]);

  const stages = [];
  for (const file of fs.readdirSync(dir).filter(f => /^ST-\d+.*\.md$/.test(f)).sort()) {
    const code = (file.match(/^(ST-\d+)/) || [])[1];
    const text = fs.readFileSync(path.join(dir, file), 'utf8');
    const lines = text.split(/\r?\n/);
    const name = lines[0].replace(/^#\s*/, '').trim();
    const stage = { code, name, intro: [], config: null, cards: [] };
    let cur = null;
    let table = null;
    // 当前槽位：卡片内「- **表**：」后面紧跟的 Markdown 表格要归到这个槽位，不能当成阶段配置表
    let slot = null;
    for (const raw of lines.slice(1)) {
      const line = raw.trimEnd();
      if (/^####\s/.test(line)) {
        if (table) { table = null; }
        slot = null;
        const m = line.match(/^####\s+(\S+)\s+(.*)$/);
        cur = { id: m[1], name: m[2], slots: [], referenceImages: [], referenceStatuses: [] };
        stage.cards.push(cur);
        continue;
      }
      if (/^\|/.test(line)) {
        if (slot) { slot.v = slot.v ? slot.v + '\n' + line : line; continue; }
        if (!table) { table = []; stage.config = table; }
        table.push(line.split('|').slice(1, -1).map(s => s.trim()));
        continue;
      }
      if (!line) { table = null; continue; }
      // V 卡参考图：非槽位元信息，必须在通用槽位正则之前匹配
      const refImage = line.match(/^-\s+\*\*参考图\*\*：(.*)$/);
      if (refImage && cur) { cur.referenceImages.push(refImage[1].trim()); continue; }
      const refStatus = line.match(/^-\s+\*\*参考图状态\*\*：(.*)$/);
      if (refStatus && cur) { cur.referenceStatuses.push(refStatus[1].trim()); continue; }
      const sm = line.match(/^-\s+\*\*([^*]+)\*\*：(.*)$/);
      if (sm && cur) {
        slot = { k: sm[1].trim(), v: sm[2].trim() };
        cur.slots.push(slot);
        continue;
      }
      // FGUI 交付内联块等嵌套子项：缩进列表行归入当前槽位，不再静默丢弃
      if (slot && cur && /^\s+-\s/.test(line)) {
        const nested = line.trim();
        slot.v = slot.v ? slot.v + '\n' + nested : nested;
        continue;
      }
      if (!cur && !table) stage.intro.push(line);
    }
    // 配置表写成 #### K-ROOM-01 创房房规 卡（基座格式，表在「表」槽里）：提成阶段配置表，
    // 卡内不再重复渲染该表；其余槽（取档键/表里没有的档/多档同时）仍按卡渲染
    const cfgCard = stage.cards.find(card => card.id === 'K-ROOM-01');
    const cfgSlot = cfgCard?.slots.find(s => s.k === '表');
    if (cfgSlot) {
      const rows = cfgSlot.v.split('\n').filter(l => /^\|/.test(l)).map(l => l.split('|').slice(1, -1).map(c => c.trim()));
      if (rows.length >= 3 && rows[0].some(c => c === '本玩法取值' || c === '取值')) {
        if (!stage.config) stage.config = rows;
        cfgCard.slots = cfgCard.slots.filter(s => s !== cfgSlot);
      }
    }
    stages.push(stage);
  }
  return { dir, title, baseDir, order, stages };
}

const META_SLOTS = ['差异', '基座'];
const stripMeta = slots => {
  if (slots.some(s => s.k === '基线')) throw new Error('槽名不规范，应为「基座」而不是「基线」：' + JSON.stringify(slots.filter(s => s.k === '基线')));
  return slots.filter(s => !META_SLOTS.includes(s.k));
};
const diffOf = card => (card.slots.find(s => s.k === '差异') || {}).v || '';
const baseOf = card => (card.slots.find(s => s.k === '基座') || {}).v || '';

// ---------- 递归展平 ----------
function loadChain(dir) {
  const chain = [];
  let cur = dir;
  for (let i = 0; i < 8; i++) {
    const lib = parseLib(cur);
    chain.unshift(lib);
    if (!lib.baseDir) break;
    cur = resolveKnowledgeLib(lib.baseDir);
    if (!fs.existsSync(cur)) throw new Error(`基线目录不存在：${lib.baseDir}`);
  }
  if (chain.length && chain[0].baseDir) throw new Error('基线链未能到达全文基线');
  return chain;
}

// 配置表统一展平成 [ID, 项, 取值, 作用域, 何时生效]，逐层按 ID 覆盖
function normalizeConfig(rows) {
  if (!rows || rows.length < 3) return rows;
  const head = rows[0].map(h => h.trim());
  const pick = (row, name) => { const i = head.indexOf(name); return i >= 0 ? row[i] : ''; };
  return [['ID', '项', '取值', '作用域', '何时生效'], ['---', '---', '---', '---', '---'],
    ...rows.slice(2).filter(r => pick(r, 'ID') || pick(r, '项'))
      .map(r => [pick(r, 'ID'), pick(r, '项'), pick(r, '本玩法取值') || pick(r, '取值'), pick(r, '作用域'), pick(r, '何时生效')])];
}

function flatten(chain) {
  const state = { stages: [] };
  const full = chain[0];
  const game = chain[chain.length - 1];
  for (const st of full.stages) {
    state.stages.push({ code: st.code, name: st.name, intro: st.intro.slice(), config: st.config ? normalizeConfig(st.config.map(r => r.slice())) : null, cards: st.cards.map(c => ({ id: c.id, name: c.name, slots: stripMeta(c.slots).map(s => ({ ...s })), referenceImages: (c.referenceImages || []).slice(), referenceStatuses: (c.referenceStatuses || []).slice() })) });
  }
  const report = { layers: [], moved: [], unmatched: [], sameAsBase: [] };
  for (const lib of chain.slice(1)) {
    const layer = { dir: path.basename(lib.dir), modified: 0, added: 0 };
    for (const st of lib.stages) {
      if (st.config) {
        const target = state.stages.find(s => s.code === st.code);
        if (!target.config) target.config = [['ID', '项', '取值', '作用域', '何时生效'], ['---', '---', '---', '---', '---']];
        for (const [id, item, value, scope, when] of normalizeConfig(st.config.map(r => r.slice())).slice(2)) {
          const hit = target.config.find(r => r[0] === id);
          if (hit) { hit[1] = item; hit[2] = value; hit[3] = scope; hit[4] = when; }
          else target.config.push([id, item, value, scope, when]);
        }
      }
      for (const card of st.cards) {
        const diff = diffOf(card);
        const biz = stripMeta(card.slots);
        let stage = state.stages.find(s => s.code === st.code);
        let found = null, foundStage = null;
        for (const s of state.stages) {
          const hit = s.cards.find(c => c.id === card.id);
          if (hit) { found = hit; foundStage = s; break; }
        }
        if (diff === '修改' && found) {
          layer.modified++;
          for (const s of biz) if (s.v !== '原文未写' || !found.slots.some(o => o.k === s.k)) {
            const t = found.slots.find(o => o.k === s.k);
            if (t) { if (s.v !== '原文未写') t.v = s.v; }
            else found.slots.push({ ...s });
          }
          found.name = card.name;
          found.referenceImages = (card.referenceImages || []).slice();
          found.referenceStatuses = (card.referenceStatuses || []).slice();
          if (foundStage.code !== st.code) {
            foundStage.cards = foundStage.cards.filter(c => c.id !== card.id);
            stage.cards.push(found);
            report.moved.push({ id: card.id, from: foundStage.code, to: st.code });
          }
        } else if (diff === '修改') {
          layer.added++;
          report.unmatched.push(card.id);
          stage.cards.push({ id: card.id, name: card.name, slots: biz.map(s => ({ ...s })), referenceImages: (card.referenceImages || []).slice(), referenceStatuses: (card.referenceStatuses || []).slice() });
        } else if (diff === '新增') {
          layer.added++;
          stage.cards.push({ id: card.id, name: card.name, slots: biz.map(s => ({ ...s })), referenceImages: (card.referenceImages || []).slice(), referenceStatuses: (card.referenceStatuses || []).slice() });
        } else if (!diff) {
          // 快照式库（基座型差异库，如云南麻将基座）的卡没有「差异」槽：整卡以本层为准覆盖下层同 ID（无同 ID 则视为新增）。
          // 中间层与叶子层都适用（叶子层即直接预览快照库本身）；不能跳过：基座快照可能含实质修改，跳过会静默丢失。
          report.sameAsBase.push(`${st.code} ${card.id}`);
          if (found) {
            found.name = card.name;
            found.slots = biz.map(s => ({ ...s }));
            found.referenceImages = (card.referenceImages || []).slice();
            found.referenceStatuses = (card.referenceStatuses || []).slice();
            if (foundStage.code !== st.code) {
              foundStage.cards = foundStage.cards.filter(c => c.id !== card.id);
              stage.cards.push(found);
              report.moved.push({ id: card.id, from: foundStage.code, to: st.code });
            }
          } else {
            layer.added++;
            stage.cards.push({ id: card.id, name: card.name, slots: biz.map(s => ({ ...s })), referenceImages: (card.referenceImages || []).slice(), referenceStatuses: (card.referenceStatuses || []).slice() });
          }
        } else {
          throw new Error(`差异槽非法：${st.code} ${card.id} = ${diff}`);
        }
      }
    }
    report.layers.push(layer);
  }
  return { state, report };
}

// ---------- 渲染 ----------
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const inline = s => esc(s).replace(/`([^`]+)`/g, '<code>$1</code>');
// 预览页是给策划 / 程序看的，正文里不该出现 T-PIG-01 这种内部卡编号：渲染时换成「卡名」
// 映射在下面主流程里用展平后的全链填充（基线链 + 本玩法都覆盖）
const NAME_BY_ID = new Map();
const ID_IN_TEXT = /`?([A-Z]{1,2}-[A-Z0-9]+-\d{2})`?/g;
function expandCardIds(text) {
  return String(text).replace(ID_IN_TEXT, (whole, id) => {
    const name = NAME_BY_ID.get(id);
    return name ? `「${name}」` : whole;   // 映射里没有的一次不动：配置项 ID、跨库引用等
  }).replace(/(?<=[一-龥，。；：、]) (?=「)/g, "");   // 「进入 T-XX-01」替完后别留中文与书名号之间的空格
}

// 槽位值可能含 Markdown 表格（查表卡），要渲染成真表格；原实现只处理行内代码，整张表会被丢掉
function rich(value) {
  const lines = expandCardIds(value).split(/\r?\n/);
  const rows = lines.filter(line => line.trim().startsWith('|'));
  if (rows.length < 2) {
    // 多行槽位值（含 FGUI 交付内联子项）：按行拼接，换行用 <br>，不再被 HTML 折叠成空格
    return lines.map(l => inline(l)).filter(l => l.trim()).join('<br>');
  }
  const text = lines.filter(line => !line.trim().startsWith('|')).join('\n').trim();
  const grid = rows
    .map(line => line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(cell => inline(cell.trim())))
    .filter(row => !row.every(cell => /^:?-{2,}:?$/.test(cell)));
  const head = grid.shift() || [];
  const body = grid.map(row => '<tr>' + row.map(cell => '<td>' + cell + '</td>').join('') + '</tr>').join('');
  return (text ? '<p>' + inline(text) + '</p>' : '') +
    '<table><thead><tr>' + head.map(cell => '<th>' + cell + '</th>').join('') + '</tr></thead><tbody>' + body + '</tbody></table>';
}

function tag(diff) {
  const cls = diff === '新增' ? 'add' : 'mod';
  return `<span class="tag ${cls}">${esc(diff)}</span>`;
}

// V 卡参考图：只本次差异 V 卡的 source/ 路径；文件存在则出图，不存在则写「缺少参考图」
// RUN_ID 由后端跑 build-preview 时通过环境变量传入（前端请求同源 /api/runs/<id>/source-asset/...）
const RUN_ID = process.env.XC_RUN_ID || '';
function referenceHtml(card) {
  if (!/^V-/.test(card.id || '')) return '';
  const list = (card.referenceImages || []).map(item => String(item).trim()).filter(Boolean);
  if (!list.length) return '';
  const items = list.map(rel => {
    const safe = rel.startsWith('source/') && !rel.includes('..');
    const exists = safe && [path.join(ROOT, ...rel.split('/')), path.join(ctx.source, ...rel.replace(/^source\//, '').split('/'))].some(file => fs.existsSync(file));
    if (!exists) return `<li class="refmissing">缺少参考图：${esc(rel)}</li>`;
    const url = RUN_ID
      ? `/api/runs/${encodeURIComponent(RUN_ID)}/source-asset/${rel.split('/').map(encodeURIComponent).join('/')}`
      : rel;
    return `<li><a href="${esc(url)}" target="_blank" rel="noreferrer"><img class="refimg" src="${esc(url)}" alt="参考图 ${esc(rel.split('/').pop())}" loading="lazy" /></a><span class="refpath">${esc(rel)}</span></li>`;
  }).join('\n');
  const stated = (card.referenceStatuses || []).some(value => /缺少参考图/.test(value));
  const note = stated && !list.some(rel => [path.join(ROOT, ...rel.split('/')), path.join(ctx.source, ...rel.replace(/^source\//, '').split('/'))].some(file => fs.existsSync(file)))
    ? '<p class="refmissing">缺少参考图</p>' : '';
  return `<div class="refs"><div class="reftitle">参考图</div>${note}<ul>${items}</ul></div>`;
}

function cardHtml(card, opts = {}) {
  const slots = opts.slots || card.slots;
  const dl = slots.map(s => `<dt>${esc(s.k)}</dt><dd>${rich(s.v)}</dd>`).join('\n');
  return `<article class="card" id="${opts.prefix || 'full'}-${esc(card.id)}">
<header><span class="cid">${esc(card.id)}</span><span class="cname">${esc(card.name)}</span>${opts.tag || ''}</header>
<dl>${dl}</dl>
${referenceHtml(card)}
</article>`;
}

// 配置项 → 引用它的卡：锚点按视图加前缀，差异视图与完整视图同时在 DOM 里，不能重名
const CFG_REF = /\bC-[A-Z][A-Z0-9]*-\d{2}\b/g;
function configLinks(cards, prefix) {
  const map = new Map();
  for (const card of cards) {
    const text = card.slots.map(s => s.v).join(' ');
    for (const id of new Set(text.match(CFG_REF) || [])) {
      if (!map.has(id)) map.set(id, []);
      map.get(id).push({ id: card.id, target: `${prefix}-${card.id}` });
    }
  }
  return map;
}

function configHtml(rows, links) {
  if (!rows || !rows.length) return '';
  const head = rows[0];
  const body = rows.slice(2);
  const iId = head.findIndex(h => h.trim() === 'ID');
  const th = [...head, '关联原子项'].map(h => `<th>${esc(h)}</th>`).join('');
  const tr = body.map(r => {
    const hits = iId >= 0 ? (links && links.get((r[iId] || '').trim())) || [] : [];
    const cell = hits.length
      ? hits.map(hit => `<a class="cfglink" href="#${esc(hit.target)}">${esc(hit.id)}</a>`).join(' ')
      : '<span class="cfgnone">无</span>';
    return '<tr>' + r.map(c => `<td>${rich(c)}</td>`).join('') + `<td>${cell}</td></tr>`;
  }).join('\n');
  return `<div class="cfg"><table><thead><tr>${th}</tr></thead><tbody>${tr}</tbody></table></div>`;
}

function stageHtml(stage, inner) {
  return `<details open><summary>${esc(stage.name)}<span class="count">${inner.count}</span></summary>
${stage.intro && !inner.noIntro ? stage.intro.map(l => `<p class="intro">${rich(l)}</p>`).join('\n') : ''}
${inner.body}
</details>`;
}

// 差异视图：仅最末层的 修改/新增；快照式库作叶子（卡没有「差异」槽）时整层按修改展示
function renderDiff(leaf, baseIds) {
  const snapshotLeaf = leaf.stages.some(st => st.cards.length) && leaf.stages.every(st => st.cards.every(c => !diffOf(c)));
  const diffOfLeaf = card => diffOf(card) || (snapshotLeaf ? '修改' : '');
  const byStage = new Map();
  const links = configLinks(leaf.stages.flatMap(st => st.cards.filter(c => ['修改', '新增'].includes(diffOfLeaf(c)))), 'diff');
  for (const st of leaf.stages) {
    const cards = st.cards.map(c => {
      const diff = diffOfLeaf(c);
      if (diff !== '修改' && diff !== '新增') return null;
      const shown = diff === '修改' && !baseIds.has(c.id) ? '新增' : diff;
      const note = diff === '修改' && !baseIds.has(c.id) ? '<p class="note">基座无此 ID</p>' : '';
      const base = baseOf(c);
      // 快照库没有「基座」槽，不凭空画一行「基座做法：无」
      const head = base || !snapshotLeaf ? `<div class="basecmp"><div><span class="lbl">基座做法</span>${rich(base || '无')}</div></div>` : '';
      return `<article class="card" id="diff-${esc(c.id)}">
<header><span class="cid">${esc(c.id)}</span><span class="cname">${esc(c.name)}</span>${tag(shown)}<span class="stage">${esc(st.code)}</span></header>
${note}${head}
<dl>${stripMeta(c.slots).map(s => `<dt>${esc(s.k)}</dt><dd>${rich(s.v)}</dd>`).join('\n')}</dl>
${referenceHtml(c)}
</article>`;
    }).filter(Boolean);
    const cfgHead = st.config ? st.config[0].map(h => h.trim()) : [];
    const iDiff = cfgHead.indexOf('差异');
    const cfgRows = st.config ? st.config.filter((r, i) => i < 2 || ['修改', '新增', '删除'].includes(r[iDiff] ?? '')) : null;
    const cfg = cfgRows && cfgRows.length > 2 ? `<p class="cfgtitle">配置差异</p>${configHtml(cfgRows, links)}` : '';
    if (cards.length || cfg) byStage.set(st.code, { stage: st, cards, cfg });
  }
  const order = (leaf.order.length ? leaf.order : leaf.stages.map(s => s.code)).filter(c => byStage.has(c));
  let n = 0;
  const body = order.map(code => {
    const { stage, cards, cfg } = byStage.get(code);
    n += cards.length;
    const cfgRows = cfg ? ((cfg.match(/<tbody>([\s\S]*?)<\/tbody>/) || [, ''])[1].match(/<tr>/g) || []).length : 0;
    const count = [cards.length ? `${cards.length} 条` : '', cfgRows ? `配置 ${cfgRows} 行` : ''].filter(Boolean).join(' ｜ ');
    return stageHtml(stage, { count: count || '无差异', body: cfg + cards.join('\n'), noIntro: true });
  }).join('\n');
  return { html: body, total: n };
}

// 完整视图：展平后的全部阶段，按阶段编号升序
function renderFull(state, order) {
  let n = 0;
  const links = configLinks(state.stages.flatMap(st => st.cards), 'full');
  const body = state.stages.map(st => {
    n += st.cards.length;
    const cfg = st.config ? configHtml(st.config, links) : '';
    return stageHtml(st, { count: `${st.cards.length} 项`, body: cfg + st.cards.map(c => cardHtml(c)).join('\n') });
  }).join('\n');
  return { html: body, total: n };
}

// ---------- 主流程 ----------
const game = process.argv[2];
if (!game) throw new Error('缺少玩法目录名参数');
const ctx = paths(ROOT, game);
const gameDir = displaySt(ROOT, game);
const chain = loadChain(gameDir);
const leaf = chain[chain.length - 1];
const { state, report } = flatten(chain);
// 卡 ID → 卡名：展平后的全链（基线 + 本玩法）都收进来，正文里的编号才能都换成名字
for (const stage of state.stages) for (const card of stage.cards) if (!NAME_BY_ID.has(card.id)) NAME_BY_ID.set(card.id, card.name);

const baseIds = new Set();
for (const s of state.stages) for (const c of s.cards) baseIds.add(c.id);

const diff = renderDiff(leaf, baseIds);
// 完整知识库（基线链展平 + 本玩法差异合并）写回 Markdown，供产物页「完整知识库」分组直接阅读
function writeFullMarkdown(outDir, state) {
  fs.mkdirSync(outDir, { recursive: true });
  for (const file of fs.readdirSync(outDir).filter(f => f.endsWith('.md'))) fs.rmSync(path.join(outDir, file));
  for (const st of state.stages) {
    const out = [`# ${st.name}`, ''];
    for (const line of st.intro || []) out.push(line);
    if ((st.intro || []).length) out.push('');
    if (st.config && st.config.length > 2) {
      const row = cells => `| ${cells.join(' | ')} |`;
      out.push(row(st.config[0]), row(st.config[1]), ...st.config.slice(2).map(row), '');
    }
    for (const card of st.cards) {
      out.push(`#### ${card.id} ${card.name}`, '');
      for (const slot of card.slots) {
        const [head, ...rest] = String(slot.v).split('\n');
        out.push(`- **${slot.k}**：${head}`);
        for (const line of rest) out.push(line.startsWith('- ') ? `  ${line}` : line);
      }
      out.push('');
    }
    const slug = st.name.replace(/^ST-\d+\s*/, '').trim() || st.code;
    fs.writeFileSync(path.join(outDir, `${st.code}-${slug}.md`), out.join('\n').replace(/\n{3,}/g, '\n\n'), 'utf8');
  }
}

const full = renderFull(state, leaf.order);

const html = `<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(leaf.title)}</title>
<style>
:root{--line:#d8dde3;--muted:#6b7785;--mod:#f6c445;--add:#5bbf7a;--bg:#fbfcfd}
*{box-sizing:border-box}
body{margin:0;padding:24px;font:15px/1.65 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;color:#1d2733;background:var(--bg)}
h1{font-size:20px;margin:0 0 4px}
.sub{color:var(--muted);font-size:13px;margin-bottom:16px}
nav{position:sticky;top:0;background:var(--bg);padding:8px 0 12px;display:flex;gap:8px;border-bottom:1px solid var(--line);z-index:5}
nav button{font:inherit;padding:6px 18px;border:1px solid var(--line);background:#fff;border-radius:6px;cursor:pointer}
nav button[aria-pressed="true"]{background:#1d2733;color:#fff;border-color:#1d2733}
details{border:1px solid var(--line);border-radius:8px;background:#fff;margin:14px 0;padding:0 16px}
summary{cursor:pointer;font-weight:600;padding:12px 0;font-size:16px}
summary .count{font-weight:400;color:var(--muted);font-size:13px;margin-left:10px}
.card{border:1px solid var(--line);border-radius:8px;padding:12px 14px;margin:12px 0 16px}
.card header{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;margin-bottom:8px}
.cid{font-family:ui-monospace,Consolas,monospace;font-size:13px;color:#33507a;background:#eef2f8;padding:1px 6px;border-radius:4px}
.cname{font-weight:600}
.stage{margin-left:auto;color:var(--muted);font-size:12px}
.tag{font-size:12px;padding:1px 8px;border-radius:10px;color:#2a2200;background:var(--mod)}
.tag.add{background:var(--add);color:#04240f}
dl{display:grid;grid-template-columns:110px 1fr;gap:6px 14px;margin:0}
dt{color:var(--muted);font-size:13px}
dd{margin:0}
code{font-family:ui-monospace,Consolas,monospace;font-size:12.5px;background:#eef2f8;padding:1px 4px;border-radius:3px}
.basecmp{border-left:3px solid var(--mod);background:#fffdf3;padding:8px 12px;margin:0 0 12px;border-radius:0 6px 6px 0}
.lbl{display:inline-block;color:#8a6a00;font-size:12px;margin-right:8px}
.intro{color:var(--muted);font-size:13px}
.note{color:#a8410a;font-size:13px;margin:0 0 8px}
.cfgtitle{font-weight:600;margin:14px 0 6px}
table{border-collapse:collapse;width:100%;font-size:13.5px}
th,td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
th{background:#f2f5f9}
.cfglink{color:#2a5d9f;text-decoration:underline;font-family:ui-monospace,Consolas,monospace;font-size:12.5px;margin-right:6px}
.cfgnone{color:var(--muted);font-size:12.5px}
.card:target{border-color:#3b7ddd;background:#f4f8ff}
.refs{margin-top:10px;border-top:1px dashed var(--line);padding-top:8px}
.reftitle{font-weight:600;font-size:13px;margin-bottom:6px}
.refs ul{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:10px}
.refs li{display:flex;flex-direction:column;gap:4px;max-width:240px}
.refimg{max-width:240px;max-height:200px;border:1px solid var(--line);border-radius:6px;background:#fff;display:block;cursor:zoom-in}
.zoommask{position:fixed;inset:0;z-index:99;background:rgba(12,20,16,.78);display:flex;align-items:center;justify-content:center;padding:24px;cursor:zoom-out}
.zoommask[hidden]{display:none}
.zoommask img{max-width:94vw;max-height:94vh;border-radius:6px;background:#fff;cursor:default;box-shadow:0 8px 32px rgba(0,0,0,.45)}
.refpath{color:var(--muted);font-size:12px;overflow-wrap:anywhere}
.refmissing{color:#a8410a;font-size:13px}
</style>
</head>
<body>
<h1>${esc(leaf.title)}</h1>
<p class="sub">差异库：${esc(path.relative(ROOT, gameDir))} ｜ 基线链：${chain.map(c => esc(c.title)).join(' → ')}</p>
<nav>
  <button type="button" data-view="diff" aria-pressed="true">差异</button>
  <button type="button" data-view="full" aria-pressed="false">完整</button>
</nav>
<section id="diff">${diff.html}</section>
<section id="full" hidden>${full.html}</section>
<script>
const btns = [...document.querySelectorAll('nav button')];
btns.forEach(b => b.addEventListener('click', () => {
  for (const s of ['diff', 'full']) document.getElementById(s).hidden = s !== b.dataset.view;
  btns.forEach(x => x.setAttribute('aria-pressed', String(x === b)));
}));
// 参考图点击放大：点图片外部（遮罩）或按 Esc 还原
const zoomMask = document.createElement('div');
zoomMask.className = 'zoommask';
zoomMask.hidden = true;
zoomMask.innerHTML = '<img alt="">';
document.body.appendChild(zoomMask);
const zoomImg = zoomMask.querySelector('img');
document.addEventListener('click', event => {
  const img = event.target.closest ? event.target.closest('.refimg') : null;
  if (img) { zoomImg.src = img.src; zoomImg.alt = img.alt; zoomMask.hidden = false; return; }
  if (event.target === zoomMask) zoomMask.hidden = true;
});
document.addEventListener('keydown', event => { if (event.key === 'Escape') zoomMask.hidden = true; });
</script>
</body>
</html>
`;

const outDir = path.dirname(ctx.preview);
fs.mkdirSync(outDir, { recursive: true });
const outFile = path.join(outDir, 'preview.html');
fs.writeFileSync(outFile, html, 'utf8');
writeFullMarkdown(ctx.full, state);

// ---------- 自检 ----------
// 只做与玩法无关的通用断言，不内置任何具体玩法的业务文案或卡 ID
const errors = [];
if (/class="tag[^"]*">沿用<\/span>/.test(diff.html)) errors.push('差异视图出现沿用类型标签');
const fullCards = (full.html.match(/class="card"/g) || []).length;
const diffCards = (diff.html.match(/class="card"/g) || []).length;
if (diffCards > fullCards) errors.push(`差异视图 ${diffCards} 条多于完整视图 ${fullCards} 张，合并结果异常`);
if (!fullCards) errors.push('完整视图没有卡');
// 完整视图每个阶段都应有内容（卡或配置表），不能空
for (const st of state.stages) {
  const hasConfig = st.config && st.config.length > 2;
  if (!st.cards.length && !hasConfig) errors.push(`完整视图阶段 ${st.code} ${st.name} 既无卡也无配置表`);
}
// 差异库所有卡 ID 必须落进完整视图
const fullIds = new Set([...full.html.matchAll(/class="cid">([^<]+)</g)].map(m => m[1]));
const leafIds = leaf.stages.flatMap(st => st.cards.filter(c => ['修改', '新增'].includes(diffOf(c))).map(c => c.id));
const lost = leafIds.filter(id => !fullIds.has(id));
if (lost.length) errors.push(`差异卡未进入完整视图：${lost.join('、')}`);
// 标修改但基线找不到同 ID 的卡，合并会退化为新增，必须报告而不是静默
if (report.unmatched.length) errors.push(`标修改但基线无同 ID：${report.unmatched.join('、')}`);
// 正文里不得残留内部卡编号：只查 dd（槽位值）；导航链接与卡片标题的编号是有意保留的定位锚点
for (const [view, viewHtml] of [['差异', diff.html], ['完整', full.html]]) {
  for (const match of viewHtml.matchAll(/<dd>([\s\S]*?)<\/dd>/g)) {
    const left = (match[1].match(/\b[A-Z]{1,2}-[A-Z0-9]+-\d{2}\b/g) || []).filter(id => NAME_BY_ID.has(id));
    if (left.length) { errors.push(`${view}视图槽位里残留卡编号：${[...new Set(left)].join('、')}`); break; }
  }
}
if (errors.length) throw new Error('自检失败：\n' + errors.join('\n'));

console.log(`输出：${path.relative(ROOT, outFile)}`);
console.log(`基线链：${chain.map(c => c.title).join(' -> ')}`);
console.log(`展平层：${report.layers.map(l => `${l.dir}(修改 ${l.modified} / 新增 ${l.added})`).join(' + ')}`);
console.log(`快照覆盖：${report.sameAsBase.length ? report.sameAsBase.join('、') : '无'}`);
console.log(`跨阶段迁移：${report.moved.length ? report.moved.map(m => `${m.id} ${m.from}->${m.to}`).join('；') : '无'}`);
console.log(`基线与差异都无的修改 ID：${report.unmatched.length ? report.unmatched.join('、') : '无'}`);
console.log(`差异视图：${diffCards} 条；完整视图：${fullCards} 张卡 / ${state.stages.length} 个阶段`);
console.log('自检通过：差异视图无沿用标签、卡数不大于完整视图、各阶段均有卡或配置表、差异卡全部入完整视图、无未匹配修改 ID、槽位无残留卡编号');

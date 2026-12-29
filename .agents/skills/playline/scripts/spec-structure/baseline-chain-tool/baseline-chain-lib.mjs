// 基线链解析库：读 packs/<type>/specs/<库>/index.md 的元数据，沿父基线一路解析到全文基座。
// 库声明仍写 knowledge/<库名>/，解析时落到当前工作区内容包的 specs/。
//
// 库类型判定（按用户约定「目录名含基座的才是基座」）：
//   目录名含「基座」且声明父基线 → 基座型差异库（B，进入 A→B 同步图）
//   目录名含「基座」且无父基线   → 全文基座（A，链的根）
//   目录名不含「基座」           → 具体玩法产物（C，可当基线被选用，但不进同步图）
//
// 父基线来源（兼容旧格式，新元数据优先）：
//   - 新：## 基线元数据 下的「- 父基线：knowledge/X/」
//   - 旧：## 基线 下的「- 目录：`knowledge/X/`」
//
// 用法（命令行）：node scripts/spec-structure/baseline-chain-tool/baseline-chain-lib.mjs <库目录名> [--json]
import { readFileSync, readdirSync, existsSync, statSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { dirname, join, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
// 仓库根：本文件在 scripts/spec-structure/baseline-chain-tool/ 下，向上 3 层。容器里 knowledge 在 /spec/knowledge（调用方传 root），本机默认取仓库根。
export const REPO_ROOT = resolve(HERE, '../../..');

export function specsRoot(workspace) {
  if (process.env.XC_KNOWLEDGE_ROOT && process.env.XC_KNOWLEDGE_ROOT.trim()) {
    return resolve(process.env.XC_KNOWLEDGE_ROOT.trim());
  }
  const root = resolve(workspace);
  const infoPath = join(root, 'req', 'xc_spce_info.json');
  const info = JSON.parse(readFileSync(infoPath, 'utf8'));
  const profile = String(info.project_profile || '').trim();
  if (!profile) throw new Error(`${infoPath} 缺少 project_profile`);
  return join(root, 'packs', profile, 'specs');
}

function defaultSpecsRoot() {
  try {
    return specsRoot(process.env.PLAYLINE_WORKSPACE || process.env.XC_WORKSPACE || process.cwd());
  } catch {
    return join(REPO_ROOT, 'pack-standard', 'example', 'specs');
  }
}

export const DEFAULT_KNOWLEDGE_ROOT = defaultSpecsRoot();
export const MAX_LAYERS = 3;

// 当前生效的 knowledge 根：默认仓库根，调用方可通过 setKnowledgeRoot 切换（如容器 /spec/knowledge）
let knowledgeRoot = DEFAULT_KNOWLEDGE_ROOT;
export const setKnowledgeRoot = root => { knowledgeRoot = resolve(root); return knowledgeRoot; };

// 父基线行的两种写法：新元数据「父基线」与旧「目录」，路径允许反引号与末尾斜杠
const PARENT_RE = /^\s*-\s*(?:\*\*)?父基线(?:\*\*)?\s*[：:]\s*`?knowledge\/([^/`]+)\/?`?\s*$/m;
const LEGACY_DIR_RE = /^\s*-\s*(?:\*\*)?目录(?:\*\*)?\s*[：:]\s*`?knowledge\/([^/`]+)\/?`?\s*$/m;

/** 父基线：元数据「父基线」优先；旧「目录」写法不能指向自己（回同步的玩法文档基线就是本库，否则成自环） */
const parentOf = (text, selfName) => {
  const explicit = text.match(PARENT_RE);
  if (explicit) return explicit[1];
  const legacy = text.match(LEGACY_DIR_RE);
  return legacy && legacy[1] !== selfName ? legacy[1] : null;
};

/** 读一个库的 index.md 原文；不存在返回 null */
const readIndex = name => {
  const file = join(knowledgeRoot, name, 'index.md');
  return existsSync(file) ? readFileSync(file, 'utf8') : null;
};

/** 库名合法性：只允许目录名一段，拒绝路径分隔与上溯 */
export function assertSafeName(name) {
  if (typeof name !== 'string' || !name || /[\\/]|^\.\.?$/.test(name)) {
    throw new Error(`非法的库名：${JSON.stringify(name)}`);
  }
  return name;
}

/** 解析单个库：类型、父库、指纹、ST 文件数 */
export function parseLibrary(name) {
  assertSafeName(name);
  const text = readIndex(name);
  if (text === null) return { name, exists: false, error: '缺少 index.md' };
  const dir = join(knowledgeRoot, name);
  const isBase = name.includes('基座');
  const parent = parentOf(text, name);
  // 全文基座必须显式声明：目录名含「基座」+ 无父基线 + 「## 类型」节写了「全文」。
  // 只靠目录名无法区分真全文基座与丢了父声明的差异库，后者必须报错而不是静默当根。
  const declaredFull = /^##\s*类型\s*$/m.test(text) && /全文/.test(text.split(/^##\s*类型\s*$/m)[1]?.split(/^##\s/m)[0] || '');
  // 类型：具体玩法产物 / 基座型差异库 / 全文基座；未显式声明全文的「基座」记为 unknown，由 resolveChain 报错
  const type = !isBase ? 'variant' : parent ? 'diff-base' : declaredFull ? 'full-base' : 'unknown';
  const stFiles = readdirSync(dir).filter(f => /^ST-\d+.*\.md$/.test(f)).sort();
  return {
    name,
    exists: true,
    type,
    parent,
    declaredFull,
    stFiles,
    fingerprint: fingerprintOf(name, stFiles),
  };
}

/**
 * 内容指纹：index.md 正文（剔除基线元数据区，否则写元数据会让自己的指纹漂移）+ 所有 ST 文件，按文件名排序后 SHA-256。
 * 排除 FGUI 交付内联块与临时文件。
 */
export function fingerprintOf(name, stFiles = null) {
  assertSafeName(name);
  const dir = join(knowledgeRoot, name);
  const files = stFiles ?? readdirSync(dir).filter(f => /^ST-\d+.*\.md$/.test(f)).sort();
  const hash = createHash('sha256');
  const index = readFileSync(join(dir, 'index.md'), 'utf8').replace(/\r\n/g, '\n');
  hash.update(index.replace(/^##\s*基线元数据\s*$[\s\S]*?(?=^##\s|$(?![\s\S]))/m, '').trimEnd());
  for (const f of files) {
    // 任务 workspace 副本可能带 **FGUI交付** 内联块（到下一个 ####/## 标题或文末），共享基座指纹不应受其影响；剥完收敛空行
    const body = readFileSync(join(dir, f), 'utf8').replace(/\r\n/g, '\n')
      .replace(/^\*\*FGUI交付\*\*[^\n]*(?:\n(?!####\s|##\s)[^\n]*)*/gm, '')
      .replace(/\n{3,}/g, '\n\n').trimEnd();
    hash.update(`\n${f}\n`).update(body);
  }
  return `sha256:${hash.digest('hex').slice(0, 16)}`;
}

/**
 * 解析从叶库到全文基座的链。
 * 返回 { ok, leaf, chain:[根→叶], layers, errors }；任一错误即 ok=false，chain 仍给出已解析部分便于展示。
 */
export function resolveChain(leafName) {
  assertSafeName(leafName);
  const walked = [];   // 按遍历顺序：叶 → 根
  const errors = [];
  const seen = new Set();
  let current = leafName;
  while (true) {
    if (seen.has(current)) { errors.push(`循环引用：${[...seen, current].join(' → ')}`); break; }
    if (walked.length >= MAX_LAYERS) { errors.push(`超过 ${MAX_LAYERS} 层：${walked.map(l => l.name).join(' → ')}`); break; }
    seen.add(current);
    const lib = parseLibrary(current);
    if (!lib.exists) { errors.push(`父库不存在或缺少 index.md：knowledge/${current}/`); break; }
    walked.push(lib);
    if (!lib.parent) break;
    current = lib.parent;
  }
  // 根 → 叶：合并有效内容时按此顺序，后出现的层覆盖前面同 ID 的定义（子库优先、父库兜底）
  const layers = walked.reverse();
  const root = layers[0];
  // 链头必须是全文基座：差异库丢了父基线声明不能静默成为假根
  if (layers.length && root.type !== 'full-base') {
    errors.push(root.type === 'unknown'
      ? `链头 ${root.name} 未声明为全文基座（需在 index.md 的「## 类型」节写「全文」），基线链不完整`
      : `链头 ${root.name} 不是全文基座，基线链不完整`);
  }
  // 中间层不能是具体玩法产物：C 不能充当别人的父基线；但 C 作为叶（被选为基线）是合法的
  for (const layer of layers.slice(1, -1)) {
    if (layer.type === 'variant') errors.push(`${layer.name} 是具体玩法产物，不能作为基线链的中间层`);
  }
  return {
    ok: errors.length === 0,
    leaf: leafName,
    // 根 → 叶
    chain: layers.map(l => l.name),
    layers,
    errors,
  };
}

/** 列出 knowledge 根目录下所有可作为基线候选的库及其链解析结果；传 root 可指定 knowledge 根（容器 /spec/knowledge） */
export function listLibraries(root = null) {
  if (root) setKnowledgeRoot(root);
  const names = readdirSync(knowledgeRoot, { withFileTypes: true })
    .filter(e => e.isDirectory() && !['Fgui', '规则检查'].includes(e.name) && existsSync(join(knowledgeRoot, e.name, 'index.md')))
    .map(e => e.name)
    .sort((a, b) => a.localeCompare(b, 'zh-CN'));
  return names.map(name => {
    const lib = parseLibrary(name);
    const chain = resolveChain(name);
    const title = readIndex(name).match(/^#\s+(.+)$/m)?.[1]?.trim() || name;
    return { name, title, ...lib, chain };
  });
}

// 命令行入口：node baseline-chain-lib.mjs <库目录名> [--json]
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const [target, ...flags] = process.argv.slice(2);
  const json = flags.includes('--json');
  if (!target) {
    console.error('用法：node baseline-chain-lib.mjs <库目录名> [--json]');
    process.exit(2);
  }
  try {
    const result = resolveChain(assertSafeName(target));
    if (json) console.log(JSON.stringify(result, null, 2));
    else {
      console.log(`库：${result.leaf}`);
      console.log(`链（根→叶）：${result.chain.join(' → ') || '（未解析）'}`);
      for (const l of result.layers) console.log(`  ${l.name}  ${l.type}  ${l.fingerprint}  ST×${l.stFiles.length}`);
      for (const e of result.errors) console.log(`  错误：${e}`);
    }
    process.exit(result.ok ? 0 : 1);
  } catch (error) {
    if (json) console.log(JSON.stringify({ ok: false, errors: [error.message] }));
    else console.error(error.message);
    process.exit(2);
  }
}

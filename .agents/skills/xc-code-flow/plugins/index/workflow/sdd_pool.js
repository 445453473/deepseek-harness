export const meta = {
  name: 'sdd_pool',
  description:
    'SDD 泛型池化派发：按 concurrency 滚动补位，调用方传 {key, prompt} 列表。'
}

// ---- pool file-conflict guard ----
// 用法：items 可带 files:[...]；同批重叠文件直接拒派，避免并发写同一文件。
function findFileConflicts(items) {
  const owner = new Map()
  const conflicts = new Map()
  for (const item of items || []) {
    const key = String((item && item.key) || '')
    const files = Array.isArray(item && item.files) ? item.files : []
    for (const raw of files) {
      const file = String(raw || '').trim()
      if (!file) continue
      if (!owner.has(file)) {
        owner.set(file, key)
        continue
      }
      const first = owner.get(file)
      if (first === key) continue
      if (!conflicts.has(file)) conflicts.set(file, [first])
      const keys = conflicts.get(file)
      if (!keys.includes(key)) keys.push(key)
    }
  }
  return [...conflicts.entries()].map(([file, keys]) => ({ file, keys }))
}

function assertDisjointFiles(items) {
  const conflicts = findFileConflicts(items)
  if (!conflicts.length) return
  const brief = conflicts
    .slice(0, 5)
    .map((c) => `${c.file} <- ${c.keys.join(' / ')}`)
    .join('; ')
  throw new Error(
    `items 的 files 存在同文件并发写：${brief}` +
      (conflicts.length > 5 ? ` …共 ${conflicts.length} 处` : '')
  )
}
// ---- end pool file-conflict guard ----

const items = (args && args.items) || []
if (!items.length) {
  throw new Error('args.items 为空：调用方必须传入 [{key, prompt}] 列表')
}

assertDisjointFiles(items)

const requested = Number((args && args.concurrency) || 8)
const concurrency = Math.max(1, Math.min(16, Number.isFinite(requested) ? requested : 8))
// 不设置 Agent 执行时限，调用方携带的时限字段不参与调度。
const defaultAgentType = (args && args.agentType) || 'general'

setConcurrency(concurrency)
const phaseName = (args && args.phase) || 'pool'
phase(phaseName)
log(`pool start items=${items.length} concurrency=${concurrency}`)

const results = new Array(items.length)
let cursor = 0
let finished = 0

async function runItem(item, index) {
  const key = (item && item.key) || String(index)
  const prompt = (item && item.prompt) || ''
  if (!prompt) {
    finished += 1
    return { key, error: 'empty prompt' }
  }
  const opts = {
    agentType: (item && item.agentType) || defaultAgentType,
    label: (item && (item.label || item.key)) || ('item-' + (index + 1)),
    phase: (item && item.phase) || phaseName,
  }
  try {
    const result = await agent(prompt, opts)
    if (result == null) {
      return { key, error: '子 Agent 未返回结果' }
    }
    return { key, result }
  } catch (err) {
    return { key, error: String(err && err.message ? err.message : err) }
  } finally {
    finished += 1
    log(`pool progress ${finished}/${items.length} key=${key}`)
  }
}

async function worker() {
  while (true) {
    const index = cursor
    cursor += 1
    if (index >= items.length) {
      return
    }
    results[index] = await runItem(items[index], index)
  }
}

const workers = Array.from(
  { length: Math.min(concurrency, items.length) },
  () => worker()
)
await Promise.all(workers)

const failed = results.filter((row) => !row || row.error)
log(`pool done ok=${items.length - failed.length}/${items.length}`)

return {
  total: items.length,
  concurrency,
  blocked: (args && args.blocked) || [],
  failed: failed.map((row) => (row && row.key) || 'unknown'),
  results
}

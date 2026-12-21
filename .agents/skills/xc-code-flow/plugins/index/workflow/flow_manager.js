export const meta = {
  name: 'sdd_flow_manager',
  description: '通用 SDD 步骤编排器：外层串行、内层可配置并发与阈值。',
}

// 通用 SDD 步骤编排器：外层步骤串行，内层按 threshold/concurrency 并发。
// 不写死玩法、模型、路径、prompt；不设置 Agent 执行时限。
//
// args:
// {
//   concurrency: 8, threshold: 4, retries: 0, agentType: 'general',
//   steps: [
//     { key: 'step-a', concurrency: 8, threshold: 4,
//       items: [{ key: 'item-1', prompt: '...' }, '...'] }
//   ]
// }

const DEFAULT_CONCURRENCY = 8
const DEFAULT_THRESHOLD = 4
const DEFAULT_RETRIES = 0
const MAX_CONCURRENCY = 16

function clampInt(value, fallback, min, max) {
  const n = Number(value)
  if (!Number.isFinite(n)) return fallback
  return Math.max(min, Math.min(max, Math.trunc(n)))
}

function pick(value, fallback) {
  return value === undefined || value === null || value === '' ? fallback : value
}

function normalizeItem(item, index, stepKey, step, cfg) {
  const fallbackKey = 'item-' + (index + 1)
  if (typeof item === 'string') {
    const key = fallbackKey
    return {
      key: key,
      label: stepKey + '/' + key,
      phase: stepKey,
      prompt: item,
      agentType: pick(step.agentType, pick(cfg.agentType, 'general')),
      model: pick(step.model, pick(cfg.model, '')),
      retries: clampInt(pick(step.retries, cfg.retries), DEFAULT_RETRIES, 0, 3),
    }
  }
  const source = item || {}
  const key = String(pick(source.key, fallbackKey))
  return {
    key: key,
    label: String(pick(source.label, stepKey + '/' + key)),
    phase: stepKey,
    prompt: String(pick(source.prompt, '')),
    agentType: pick(source.agentType, pick(step.agentType, pick(cfg.agentType, 'general'))),
    model: pick(source.model, pick(step.model, pick(cfg.model, ''))),
    retries: clampInt(
      pick(source.retries, pick(step.retries, cfg.retries)),
      DEFAULT_RETRIES,
      0,
      3
    ),
  }
}

function normalizeStep(step, index, cfg) {
  const source = step || {}
  const key = String(pick(source.key, pick(source.name, 'step-' + (index + 1))))
  const rawItems = Array.isArray(source.items) ? source.items : []
  return {
    key: key,
    items: rawItems.map((item, i) => normalizeItem(item, i, key, source, cfg)),
    concurrency: clampInt(pick(source.concurrency, cfg.concurrency), DEFAULT_CONCURRENCY, 1, MAX_CONCURRENCY),
    threshold: clampInt(pick(source.threshold, cfg.threshold), DEFAULT_THRESHOLD, 1, 10000),
  }
}

function agentOptions(item) {
  const opts = {
    agentType: item.agentType,
    label: item.label,
    phase: item.phase,
  }
  if (item.model) opts.model = item.model
  if (item.retries > 0) opts.retries = item.retries
  return opts
}

async function runItem(item) {
  if (!item.prompt.trim()) {
    return { key: item.key, ok: false, error: 'empty prompt' }
  }
  try {
    const result = await agent(item.prompt, agentOptions(item))
    if (result == null) {
      return { key: item.key, ok: false, error: '子 Agent 未返回结果' }
    }
    return { key: item.key, ok: true, result: result }
  } catch (err) {
    const message = (err && err.message) || String(err)
    return { key: item.key, ok: false, error: message }
  }
}

async function runStep(step) {
  phase(step.key)
  if (step.items.length === 0) {
    return { key: step.key, ok: true, total: 0, failed: 0, skipped: true, results: [] }
  }

  let results = []
  if (step.items.length <= step.threshold) {
    for (const item of step.items) {
      results.push(await runItem(item))
    }
  } else {
    setConcurrency(step.concurrency)
    results = await parallel(step.items.map(item => () => runItem(item)))
  }

  const failed = results.filter(r => !r.ok)
  return {
    key: step.key,
    ok: failed.length === 0,
    total: results.length,
    failed: failed.length,
    skipped: false,
    failedItems: failed,
    results: results,
  }
}

const cfg = args || {}
const steps = (Array.isArray(cfg.steps) ? cfg.steps : []).map((step, i) => normalizeStep(step, i, cfg))

if (steps.length === 0 || steps.every(step => step.items.length === 0)) {
  throw new Error('args.steps 为空：调用方必须传入至少一个带 items 的 step')
}

const summaries = []
for (const step of steps) {
  summaries.push(await runStep(step))
}

return {
  ok: summaries.every(s => s.ok),
  steps: summaries,
}

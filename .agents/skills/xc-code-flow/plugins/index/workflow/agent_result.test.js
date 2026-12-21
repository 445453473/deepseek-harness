import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'

const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor

async function run(file, args, responses) {
  const source = fs.readFileSync(new URL(file, import.meta.url), 'utf8')
  const script = source.replace(/^export const meta\s*=/, 'const meta =')
  const options = []
  let index = 0
  const agent = async (_prompt, opts) => {
    options.push(opts)
    const result = responses[index++]
    if (result instanceof Error) throw result
    return result
  }
  const execute = new AsyncFunction('args', 'agent', 'parallel', 'setConcurrency', 'phase', 'log', script)
  const result = await execute(args, agent, (jobs) => Promise.all(jobs.map((job) => job())), () => {}, () => {}, () => {})
  return { result, options }
}

test('池化：空结果和异常逐项失败，其他任务继续', async () => {
  const items = ['a', 'b', 'c'].map((key) => ({ key, prompt: key }))
  const { result, options } = await run('./sdd_pool.js', { items }, ['完成', null, new Error('中断')])
  assert.deepEqual(result.failed, ['b', 'c'])
  assert.equal(result.results[0].result, '完成')
  assert.match(result.results[1].error, /未返回结果/)
  assert.equal(result.results[2].error, '中断')
  assert.equal(options[0].timeoutMs, undefined)
})

test('池化默认并发为 8，允许显式配置', async () => {
  const items = [{ key: 'a', prompt: 'a' }]
  const defaults = await run('./sdd_pool.js', { items }, ['完成'])
  const invalid = await run('./sdd_pool.js', { items, concurrency: 'invalid' }, ['完成'])
  const configured = await run('./sdd_pool.js', { items, concurrency: 12 }, ['完成'])
  assert.equal(defaults.result.concurrency, 8)
  assert.equal(invalid.result.concurrency, 8)
  assert.equal(configured.result.concurrency, 12)
})

test('池与编排器不向 Agent 传执行超时', async () => {
  const pool = await run('./sdd_pool.js', { agentTimeoutMs: 1, items: [{ key: 'a', prompt: 'a', timeoutMs: 2 }] }, ['完成'])
  const manager = await run('./flow_manager.js', { timeoutMs: 1, steps: [{ key: 'a', timeoutMs: 2, items: [{ key: 'b', prompt: 'b', timeoutMs: 3 }] }] }, ['完成'])
  assert.equal(pool.options[0].timeoutMs, undefined)
  assert.equal(manager.options[0].timeoutMs, undefined)
})

test('编排器：空结果计入失败，保留独立步骤结果', async () => {
  const steps = [{ key: 'first', items: [{ key: 'a', prompt: 'a' }, { key: 'b', prompt: 'b' }] }]
  const { result } = await run('./flow_manager.js', { steps }, ['完成', null])
  assert.equal(result.ok, false)
  assert.equal(result.steps[0].failed, 1)
  assert.equal(result.steps[0].failedItems[0].key, 'b')
  assert.match(result.steps[0].failedItems[0].error, /未返回结果/)
})

test('正常空字符串和结构化结果保持原样', async () => {
  const pool = await run('./sdd_pool.js', { items: [{ key: 'a', prompt: 'a' }] }, [''])
  const manager = await run('./flow_manager.js', { steps: [{ key: 'step', items: [{ key: 'b', prompt: 'b' }] }] }, [{ value: 0 }])
  assert.deepEqual(pool.result.failed, [])
  assert.equal(pool.result.results[0].result, '')
  assert.equal(manager.result.ok, true)
  assert.deepEqual(manager.result.steps[0].results[0].result, { value: 0 })
})

test('池化按已确认 type 命名，阻塞项原样返回', async () => {
  const items = [{ key: 'alpha', prompt: '设计', files: ['alpha.md'] }]
  const blocked = [{ type: 'beta', reason: '缺输入' }]
  const { result, options } = await run('./sdd_pool.js', { items, blocked }, ['完成'])
  assert.equal(options[0].label, 'alpha')
  assert.deepEqual(result.blocked, blocked)
})

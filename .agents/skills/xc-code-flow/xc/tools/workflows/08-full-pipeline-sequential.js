// 顺序串联 00-sync-spec → 01-arch → 02-design-detail → 03-code → 05-test-rule → 04-verify
// 每个子 workflow 的 checks 全部通过后，才执行下一个；任一失败即停止并返回汇总
// 父脚本纯编排：自己不调 agent，全部经 workflow() 子流程 dispatch

export const meta = {
  name: 'full_pipeline_sequential',
  description: '顺序串联 00/01/02/03/05/04 六个子 workflow，前一步全通过才进入下一步',
}

const configPath = (args && args.configPath) || 'xc/tools/workflows\\TestConfig.json'

const passArgs = { configPath: configPath }
if (args && args.lane) passArgs.lane = args.lane
if (args && args.scene) passArgs.scene = args.scene
if (args && args.dir) passArgs.dir = args.dir
if (args && args.targetRoot) passArgs.targetRoot = args.targetRoot
if (args && args.cards) passArgs.cards = args.cards
if (args && args.noPhase) passArgs.noPhase = args.noPhase
if (args && args.model) passArgs.model = args.model
// 身份副本由本父流程统一同步（00 的 git pull 之后会再同步一次），子 workflow 收到标记后不再重复同步
passArgs.identitySynced = true

// 公共准备（子 workflow）：同步身份副本 + 读 TestConfig.json Models 六个分类，按步骤透传给子 workflow
const DEFAULT_MODEL = 'biangfeng-gateway/deepseek-v4.1-flash-official'
const prepAll = await workflow(
  { scriptPath: 'xc/tools/workflows/common/prepare-run.js', label: '准备运行环境' },
  { category: 'all' }
)
const modelsCfg = (prepAll && prepAll.models) || null
if (!(prepAll && prepAll.identity_ok)) {
  log('身份副本同步未生效（复制失败），沿用现有 xc_spce_info.json')
}
const stepModel = (cat) => (args && args.model) || (modelsCfg && modelsCfg[cat]) || DEFAULT_MODEL

const hasChecks = (r) => !!(r && Array.isArray(r.checks))
const failedOf = (r) => (hasChecks(r) ? r.checks.filter((c) => !c.ok) : [])

const steps = []
const results = {}

const runStep = async (name, scriptPath, okFn, extraArgs) => {
  phase(name)
  const stepArgs = Object.assign({}, passArgs, extraArgs || {})
  let r = null
  let err = null
  try {
    r = await workflow(scriptPath, stepArgs)
  } catch (e) {
    err = String((e && e.message) || e)
  }

  let ok = false
  const problems = []
  if (err) {
    problems.push('子 workflow 抛错：' + err)
  } else if (!r) {
    problems.push('子 workflow 返回空值')
  } else if (hasChecks(r)) {
    const failed = failedOf(r)
    ok = r.checks.length > 0 && failed.length === 0
    for (const c of failed) {
      problems.push(c.phase + '：' + ((c.problems && c.problems.join('; ')) || '未通过'))
    }
  } else {
    ok = true
  }

  if (ok && typeof okFn === 'function') {
    const extra = okFn(r)
    if (extra !== true) {
      ok = false
      problems.push(typeof extra === 'string' ? extra : '附加判定未通过')
    }
  }

  steps.push({ name: name, script: scriptPath, ok: ok, problems: problems, model: stepArgs.model || null, checks: hasChecks(r) ? r.checks : null })
  results[name] = r
  log('[' + (ok ? '通过' : '失败') + '] ' + name + (problems.length ? ' -> ' + problems.join(' | ') : ''))
  return ok
}

phase('编排')

const ok00 = await runStep(
  '00 同步 spec',
  'xc/tools/workflows/spec/00-sync-spec-to-xtemp.js',
  (r) => (r.cover ? true : '00 未返回覆盖结果（cover 为空），视为失败'),
  { model: stepModel('spec') }
)

// 00 的 git pull 可能把 canonical 还原成远端版本，进入 01 前再同步一次身份副本
// （子 workflow 收到 passArgs.identitySynced 后自己不再同步，由本父流程负责）
if (ok00) {
  const prepAfterPull = await workflow(
    { scriptPath: 'xc/tools/workflows/common/prepare-run.js', label: '准备运行环境-拉取后同步' },
    { skipModelRead: true }
  )
  if (!(prepAfterPull && prepAfterPull.identity_ok)) {
    log('拉取后身份副本同步未生效（复制失败），沿用现有 xc_spce_info.json')
  }
}

let ok01 = false
let ok02 = false
let ok03 = false
let ok05 = false
let ok04 = false

if (ok00) {
  ok01 = await runStep('01 架构设计', 'xc/tools/workflows/arch/01-arch-parallel-lanes.js', null, { model: stepModel('arch') })
}
if (ok01) {
  ok02 = await runStep('02 详细设计', 'xc/tools/workflows/design/02-design-detail-parallel-lanes.js', null, { model: stepModel('design') })
}

const archResult = results['01 架构设计']
const module = (args && args.module) || (archResult && archResult.module) || 'unknown'

if (ok02) {
  const codeArgs = { module: module, model: stepModel('code') }
  if (args && args.modelId) codeArgs.modelId = args.modelId
  if (args && args.modelName) codeArgs.modelName = args.modelName
  if (args && args.cleanBefore !== undefined) codeArgs.cleanBefore = args.cleanBefore
  ok03 = await runStep(
    '03 逻辑写码',
    'xc/tools/workflows/code/03-code-parallel-lanes.js',
    (r) => (r.ok === true ? true : '03 返回 ok=false，视为失败'),
    codeArgs
  )
}

if (ok03) {
  ok05 = await runStep(
    '05 规则测试',
    'xc/tools/workflows/test-rule/05-test-rule.js',
    (r) => (r.ok === true ? true : '05 返回 ok=false，视为失败'),
    { model: stepModel('test-rule') }
  )
}

// 协议适配由本父流程执行一次（子 workflow 只能一层嵌套：08 → localdev-sync / 04 均为 depth 1）
// 结果经 args 传给 04，04 不再自己调用
let syncRes = null
if (ok05) {
  syncRes = await workflow(
    { scriptPath: 'xc/tools/workflows/verify/localdev-sync.js', label: '协议适配' },
    { module: module, gameid: module, moduleDir: 'xtemp/' + module, model: stepModel('verify'), skillBase: 'skills/6-test-verify/test-verify-skill' }
  )
  if (!syncRes) {
    syncRes = { ok: false, status: 'fail', hard_block: true, problems: ['协议适配子 workflow 未返回结果'] }
  }
  if (!syncRes.ok) {
    log('协议适配未通过：' + ((syncRes.problems || []).join('; ') || 'hard_block=' + syncRes.hard_block))
  }
}

if (ok05) {
  ok04 = await runStep(
    '04 验收校验',
    'xc/tools/workflows/verify/04-verify-parallel-lanes.js',
    (r) => (r.phase_written === 'verify_failed' ? 'phase 被写为 verify_failed，视为失败' : true),
    { model: stepModel('verify'), syncResult: syncRes }
  )
}

const allOk = steps.length === 6 && steps.every((s) => s.ok)
const firstFailed = steps.filter((s) => !s.ok)[0]

phase('汇总')

return {
  ok: allOk,
  steps: steps,
  stopped_at: allOk ? null : (firstFailed ? firstFailed.name : '未执行'),
  reports: {
    arch: (results['01 架构设计'] && results['01 架构设计'].report) || null,
    design: (results['02 详细设计'] && results['02 详细设计'].report) || null,
    testRule: (results['05 规则测试'] && results['05 规则测试'].report_path) || null,
    verify: (results['04 验收校验'] && results['04 验收校验'].report_path) || null,
  },
}

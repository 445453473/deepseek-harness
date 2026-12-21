// 5-test-rule 编排：闸门 → 规则回放 → 产物核对。本阶段不写 verified。
// 设计面必须已经 specified；产物只落 5-test-rule/。

export const meta = {
  name: 'test_rule_sequential',
  description: '5-test-rule：在 implemented 之后做游戏逻辑规则回放，不写 verified',
}

const configPath = (args && args.configPath) || 'xc/tools/workflows\\TestConfig.json'
const DEFAULT_MODEL = 'biangfeng-gateway/deepseek-v4.1-flash-official'
let modelId = (args && args.model) || ''
if (!modelId || !(args && args.identitySynced)) {
  const prep = await workflow(
    { scriptPath: 'xc/tools/workflows/common/prepare-run.js', label: '准备运行环境' },
    { category: 'test-rule', existingModel: modelId, skipIdentitySync: !!(args && args.identitySynced), configPath: configPath }
  )
  if (!modelId) modelId = (prep && prep.model) || DEFAULT_MODEL
  if (!(prep && prep.identity_ok)) log('身份副本同步未生效（复制失败），沿用现有 xc_spce_info.json')
}

const checks = []

phase('闸门')

const gate = await agent(
  '你是 05-test-rule workflow 的闸门 Agent。\n' +
  '1. 读 xtemp/change.yaml，取 game_info.game_id 作为 module、project_profile 作为 profile，并返回 phase。\n' +
  '2. 读 xc/profiles/<profile>/profile.yaml 的 common.lanes.test。若显式为 false（如 zipai），则 ok=false，output 必须含「测试设计 lane 已关闭」，停止；禁止跑 cli.py check，禁止伪造 specified。\n' +
  '3. 运行 py -3 xc/tools/common/tool-common-check-phase.py implemented。退出码非 0 则 ok=false，停止。禁止改前面阶段产物，禁止回写 phase。\n' +
  '4. 运行 python3 xc/tools/xc-test/cli.py check --module <module>。退出码非 0，或 3-design/runtime/test/7-check/status.json、3-design/test/7-check/PLAN.md 缺失，则 ok=false。\n' +
  '【返回】只返回纯 JSON：{"module":"...","phase":"...","ok":true,"output":"..."}。',
  {
    agentType: 'general',
    model: modelId,
    label: '闸门',
    timeoutMs: 3600000,
    schema: {
      type: 'object',
      properties: {
        module: { type: 'string' },
        phase: { type: 'string' },
        ok: { type: 'boolean' },
        output: { type: 'string' },
      },
      required: ['module', 'ok'],
    },
  }
)

const gateOk = !!(gate && gate.ok)
const module = (gate && gate.module) || (args && args.module) || 'unknown'
checks.push({
  phase: '闸门',
  ok: gateOk,
  problems: gateOk ? [] : ['闸门失败' + (gate && gate.output ? '：' + gate.output : '')],
})

phase('规则测试')

function stepOf(next) {
  const s = String(next || '')
  if (!s) return 'done'
  if (/修 3-req|修 4-case|修 plan_ready|迁走验证面|用例表缺失/.test(s)) return 'blocked'
  if (/\[repair\]|diagnose\/fix|diagnose_fix_rerun/.test(s)) return 'fixed'
  if (/so-prep/.test(s)) return 'so_prep'
  if (/env --module/.test(s)) return 'env'
  if (/fixtures --stage|action.: .fixtures|\[execute\].*fixtures/.test(s)) return 'fixtures'
  if (/data --draft|修 data schema|limits|data_draft|data_fix|\[execute\].*data/.test(s)) return 'data'
  if (/run --module|\[execute\].*run|action.: .run/.test(s)) return 'run'
  if (/波次空|主链已齐|无线头可/.test(s)) return 'promote'
  if (/自修耗尽|依赖未满足未跑/.test(s)) return 'idle'
  return 'blocked'
}

/** 本波全部可派工项：repair∥execute（跨线）；同波内先 repair 再 execute；禁止「先跑完再圈末修」。 */
function collectWaveJobs(steps, wavePool) {
  const jobs = []
  const pool = Array.isArray(wavePool) ? wavePool : []
  for (let i = 0; i < pool.length; i++) {
    const w = pool[i] || {}
    const sid = String(w.stage_id || '')
    const kind = String(w.kind || '')
    const action = String(w.action || '')
    if (!sid) continue
    if (kind === 'repair' || action === 'diagnose_fix_rerun') {
      jobs.push({
        step: 'fixed',
        kind: 'repair',
        stage_id: sid,
        next: '[repair] diagnose/fix --stage ' + sid + ' → record → run --rerun',
      })
      continue
    }
    if (kind !== 'execute') continue
    if (action === 'run') {
      jobs.push({ step: 'run', kind: 'execute', stage_id: sid, next: '[execute] run --stage ' + sid })
    } else if (action === 'fixtures') {
      jobs.push({ step: 'fixtures', kind: 'execute', stage_id: sid, next: '[execute] fixtures --stage ' + sid })
    } else if (action === 'data_draft' || action === 'limits' || action === 'data_fix') {
      jobs.push({ step: 'data', kind: 'execute', stage_id: sid, next: '[execute] data/limits --stage ' + sid })
    }
  }
  if (jobs.length) return jobs
  // 回落：从 next_steps 解析 [repair]/[execute]（及兼容旧行）
  const list = Array.isArray(steps) ? steps : []
  const bootstrap = []
  const repairs = []
  const executes = []
  for (let i = 0; i < list.length; i++) {
    const text = String(list[i] || '')
    const step = stepOf(text)
    if (step === 'so_prep' || step === 'env') bootstrap.push({ step: step, kind: 'bootstrap', next: text })
    else if (step === 'fixed') repairs.push({ step: 'fixed', kind: 'repair', next: text })
    else if (step === 'data' || step === 'fixtures' || step === 'run') {
      executes.push({ step: step, kind: 'execute', next: text })
    }
  }
  return bootstrap.concat(repairs, executes)
}

const STEP_SKILL = {
  so_prep: 'skills/5-test-rule/2-test-so-prep-skill/SKILL.md',
  env: 'skills/5-test-rule/1-test-env-skill/SKILL.md',
  data: 'skills/5-test-rule/3-test-data-skill/SKILL.md',
  fixtures: 'skills/5-test-rule/4-test-fixture-skill/SKILL.md',
  run: 'skills/5-test-rule/5-test-run-skill/SKILL.md',
  fixed: 'skills/5-test-rule/6-test-fixed-skill/SKILL.md',
  promote: 'skills/5-test-rule/7-test-kb-evolve-skill/SKILL.md',
}

const stepSchema = {
  type: 'object',
  properties: {
    ok: { type: 'boolean' },
    problems: { type: 'array', items: { type: 'string' } },
  },
  required: ['ok'],
}

const VERIFY = 3
const MAX_WAVES = 80

async function dispatchStep(step, label, instructions) {
  return await agent(
    'module=' + module + '。你是子 Agent，只处理这一步。\n' +
    instructions + '\n' +
    '只读并执行 ' + STEP_SKILL[step] + '。\n' +
    '只写 xtemp/' + module + '/5-test-rule/。\n' +
    '这一步收口才 ok=true。返回 {ok, problems[]}。',
    { agentType: 'general', model: modelId, label: label, timeoutMs: 3600000, schema: stepSchema }
  )
}

let ran
if (gateOk) {
  const started = await agent(
    'module=' + module + '。只做阶段登记，不跑测试。\n' +
    '1) py -3 xc/tools/common/tool-common-stage-run.py start --stage 5-test-rule --module-dir xtemp/' + module + '\n' +
    '2) py -3 xc/tools/common/tool-common-run-manifest.py create --module-dir xtemp/' + module + ' --stage 5-test-rule\n' +
    '两条都成功才 ok=true。返回 {ok, problems[]}。',
    { agentType: 'general', model: modelId, label: '阶段登记', timeoutMs: 3600000, schema: stepSchema }
  )
  if (!started || !started.ok) {
    ran = { ok: false, problems: (started && started.problems) || ['阶段登记失败'] }
  } else {
    const compiled = await dispatchStep(
      'so_prep',
      '编译',
      '这一步只执行一次。只编译 debug SO 到 1-so。编译失败就在本步排查后重试。不要跑 env，不要进入造数、编码、回放。'
    )
    if (!compiled || !compiled.ok) {
      ran = { ok: false, problems: (compiled && compiled.problems) || ['编译未过'] }
    } else {
      const envOk = await dispatchStep(
        'env',
        '环境',
        '这一步只执行一次。只跑 cli.py env。未过就在本步排查后重试。不要进入造数、编码、回放。'
      )
      if (!envOk || !envOk.ok) {
        ran = { ok: false, problems: (envOk && envOk.problems) || ['环境未过'] }
      } else {
        let wave = 0
        let failSig = ''
        let failSeen = 0
        let stallSig = ''
        let stallSeen = 0
        ran = { ok: false, problems: ['波次环未收口'] }
        while (wave < MAX_WAVES) {
          wave++
          phase('第 ' + wave + ' 波')
          const snap = await agent(
            'module=' + module + '。在仓库根只运行：\n' +
            'python3 xc/tools/xc-test/cli.py check --module ' + module + ' --json\n' +
            '不要改文件。\n' +
            '从 JSON 取：next、next_steps；schedule.wave_pool、schedule.ready_repair、schedule.ready_execute、schedule.failed_exhausted（没有则空数组）。\n' +
            '用例清点只抄同一份 JSON 的 census：total、passed、failed、blocked、not_run、open_failures、passed_ids、failed_ids、not_run_ids。\n' +
            'census 没有这些字段时，数字都填 -1，三个 id 列表为空。\n' +
            '返回上述全部字段。',
            {
              agentType: 'general',
              model: modelId,
              label: 'check-wave-' + wave,
              timeoutMs: 3600000,
              schema: {
                type: 'object',
                properties: {
                  next: { type: 'string' },
                  next_steps: { type: 'array', items: { type: 'string' } },
                  wave_pool: { type: 'array', items: { type: 'object' } },
                  ready_repair: { type: 'array', items: { type: 'string' } },
                  ready_execute: { type: 'array', items: { type: 'string' } },
                  failed_exhausted: { type: 'array', items: { type: 'string' } },
                  total: { type: 'number' },
                  passed: { type: 'number' },
                  failed: { type: 'number' },
                  blocked: { type: 'number' },
                  not_run: { type: 'number' },
                  open_failures: { type: 'number' },
                  passed_ids: { type: 'array', items: { type: 'string' } },
                  failed_ids: { type: 'array', items: { type: 'string' } },
                  not_run_ids: { type: 'array', items: { type: 'string' } },
                },
                required: ['next', 'next_steps', 'total', 'passed', 'failed', 'blocked', 'not_run', 'open_failures'],
              },
            }
          )
          if (!snap) {
            ran = { ok: false, problems: ['check 没有返回'] }
            break
          }
          const steps = Array.isArray(snap.next_steps) && snap.next_steps.length
            ? snap.next_steps
            : (snap.next ? [snap.next] : [])
          const jobs = collectWaveJobs(steps, snap.wave_pool)
          const next = (jobs[0] && jobs[0].next) || steps[0] || snap.next || ''
          const step0 = jobs[0] ? jobs[0].step : stepOf(next)
          const notRun = Number(snap.not_run)
          const blockedN = Number(snap.blocked)
          const total = Number(snap.total)
          const passedN = Number(snap.passed)
          const failedN = Number(snap.failed)
          const openN = snap.open_failures == null ? failedN : Number(snap.open_failures)
          const counted = [total, passedN, failedN, blockedN, notRun, openN].every((n) => Number.isFinite(n) && n >= 0)
          const lists = {
            passed_ids: snap.passed_ids || [],
            failed_ids: snap.failed_ids || [],
            not_run_ids: snap.not_run_ids || [],
          }
          if (!counted) {
            ran = { ok: false, problems: ['check 没有带回用例清点'], ...lists }
            break
          }
          const allGreen = total > 0 && notRun === 0 && blockedN === 0 && failedN === 0 && openN === 0 && passedN === total
          if (allGreen) {
            ran = { ok: true, problems: [], ...lists }
            break
          }
          // 设计面阻断
          if (step0 === 'blocked' || /修 3-req|修 4-case|修 plan_ready|迁走验证面/.test(String(next))) {
            ran = { ok: false, problems: ['本循环消除不了：' + next], ...lists }
            break
          }
          if (step0 === 'so_prep' || step0 === 'env') {
            ran = { ok: false, problems: ['编译和环境已各执行一次，check 仍要求：' + next], ...lists }
            break
          }
          if (!jobs.length) {
            const exhausted = Array.isArray(snap.failed_exhausted) ? snap.failed_exhausted : []
            const fsig = lists.failed_ids.slice().sort().join(',') + '#' + openN
            if (fsig === failSig) failSeen += 1
            else { failSig = fsig; failSeen = 1 }
            if (failedN > 0 && failSeen >= VERIFY) {
              ran = {
                ok: false,
                problems: ['失败指纹连续 ' + VERIFY + ' 波不变：' + lists.failed_ids.join('、') +
                  (exhausted.length ? '；耗尽=' + exhausted.join('、') : '') +
                  (lists.not_run_ids.length ? '；依赖未跑=' + lists.not_run_ids.join('、') : '')],
                ...lists,
              }
              break
            }
            if (failedN === 0) {
              ran = {
                ok: false,
                problems: ['wave_pool 空且无失败可修；未跑：' + lists.not_run_ids.join('、')],
                ...lists,
              }
              break
            }
            // 有失败但不在 pool（例如仅 exhausted）→ 停
            ran = {
              ok: false,
              problems: ['wave_pool 空；失败已耗尽或不可修：' + (exhausted.join('、') || lists.failed_ids.join('、'))],
              ...lists,
            }
            break
          }
          const stall = jobs.map((j) => j.kind + ':' + (j.stage_id || j.next)).sort().join('|') +
            '#' + lists.failed_ids.slice().sort().join(',') + '#' + lists.not_run_ids.slice().sort().join(',')
          if (stall === stallSig) stallSeen += 1
          else { stallSig = stall; stallSeen = 1 }
          if (stallSeen >= VERIFY) {
            ran = {
              ok: false,
              problems: ['同波任务集连续 ' + VERIFY + ' 次无推进：' + stall],
              ...lists,
            }
            break
          }
          log('第 ' + wave + ' 波 jobs=' + jobs.length +
            ' repair=' + jobs.filter((j) => j.kind === 'repair').length +
            ' execute=' + jobs.filter((j) => j.kind === 'execute').length)
          // 同波派完全部线头（repair∥execute 语义同波；本 JS 默认同波顺序派发，不启多 Agent 真∥）
          let waveOk = true
          for (let ji = 0; ji < jobs.length; ji++) {
            const job = jobs[ji]
            const hint = job.kind === 'repair'
              ? '本波 kind=repair：只修失败线头（分类→改场景/移交→run --rerun）。禁止当新阶开工重造。\n'
              : '本波 kind=execute：只推进线头造数/编码/回放。勿跑 requires 未过的下游。\n'
            const did = await dispatchStep(
              job.step,
              job.kind + '-' + wave + '-' + (job.stage_id || job.step) + '-' + ji,
              '第 ' + wave + ' 波（共 ' + jobs.length + ' 个线头任务，当前 ' + (ji + 1) + '）。\n' +
              hint +
              '任务原文：' + job.next + '\n' +
              '只运行本任务点名的 CLI，再在本步内排查。\n' +
              '不要编译 SO，不要跑 env，不要做知识库回写。'
            )
            if (!did || !did.ok) {
              waveOk = false
              log('第 ' + wave + ' 波 ' + job.step + ' 未收口：' + job.next)
            }
          }
          if (!waveOk) log('第 ' + wave + ' 波部分任务未收口，继续 check')
          // 更新失败指纹（有失败时）
          if (failedN > 0) {
            const fsig = lists.failed_ids.slice().sort().join(',') + '#' + openN
            if (fsig === failSig) failSeen += 1
            else { failSig = fsig; failSeen = 1 }
          } else {
            failSig = ''
            failSeen = 0
          }
        }
        if (!ran.ok && wave >= MAX_WAVES && ran.problems && ran.problems[0] === '波次环未收口') {
          ran = { ok: false, problems: ['超过 ' + MAX_WAVES + ' 波仍未收口'] }
        }
      }
    }
    if (ran.ok) {
      const kept = {
        passed_ids: ran.passed_ids || [],
        failed_ids: ran.failed_ids || [],
        not_run_ids: ran.not_run_ids || [],
      }
      const promoted = await dispatchStep(
        'promote',
        '回写',
        '全部用例已通过。知识库回写只执行一次。不要再跑造数、编码、回放、修复。'
      )
      if (!promoted || !promoted.ok) {
        ran = { ok: false, problems: (promoted && promoted.problems) || ['回写未完成'], ...kept }
      } else {
        const closed = await agent(
          'module=' + module + '。测试已全部通过，回写已做完。只做产物登记，不改场景。\n' +
          '1) 在 xtemp/' + module + '/5-test-rule/1-so/ 找到实际的 lib*-debug-Logic*.so\n' +
          '2) 对该具体相对路径、5-test-rule/runtime/state.json、5-test-rule/5-run/report.md 逐项：\n' +
          'py -3 xc/tools/common/tool-common-run-manifest.py link --module-dir xtemp/' + module + ' --stage 5-test-rule --artifact <相对路径>\n' +
          '3) py -3 xc/tools/common/tool-common-stage-run.py mark --stage 5-test-rule --module-dir xtemp/' + module + '\n' +
          '4) py -3 xc/tools/common/tool-common-run-manifest.py summary --module-dir xtemp/' + module + ' --stage 5-test-rule\n' +
          '缺文件则 ok=false。返回 {ok, problems[]}。',
          { agentType: 'general', model: modelId, label: '收口', timeoutMs: 3600000, schema: stepSchema }
        )
        ran = closed && closed.ok
          ? { ok: true, problems: [], ...kept }
          : { ok: false, problems: (closed && closed.problems) || ['收口失败'], ...kept }
      }
    } else {
      await agent(
        'module=' + module + '。运行：\n' +
        'py -3 xc/tools/common/tool-common-stage-run.py fail --stage 5-test-rule --module-dir xtemp/' + module +
        ' --result failed --step loop --reason ' + JSON.stringify((ran.problems || ['未收口']).join('；')) + '\n' +
        '返回 {ok:true, problems:[]}。',
        { agentType: 'general', model: modelId, label: '记录失败', timeoutMs: 3600000, schema: stepSchema }
      )
    }
  }
} else {
  ran = { ok: false, problems: ['闸门未通过，跳过规则测试'] }
}
checks.push({
  phase: '规则测试',
  ok: !!(ran && ran.ok),
  problems: (ran && ran.problems) || (ran ? [] : ['规则测试 agent 未返回结果']),
})

phase('产物核对')

let valve
if (checks.every((c) => c.ok)) {
  valve = await agent(
    '核对 xtemp/' + module + '/ 下 5-test-rule/1-so 有非空 debug Logic .so，且 5-test-rule/runtime/state.json、5-test-rule/5-run/report.md 存在且非空。缺任一项 ok=false。不要写 verified，不要改 change.yaml。返回 {ok, problems[]}。',
    {
      agentType: 'general',
      model: modelId,
      label: '产物核对',
      timeoutMs: 3600000,
      schema: {
        type: 'object',
        properties: { ok: { type: 'boolean' }, problems: { type: 'array', items: { type: 'string' } } },
        required: ['ok'],
      },
    }
  )
} else {
  valve = { ok: false, problems: ['前序未通过，未核对产物'] }
}
checks.push({
  phase: '产物核对',
  ok: !!(valve && valve.ok),
  problems: (valve && valve.problems) || (valve ? [] : ['产物核对 agent 未返回结果']),
})

const ok = checks.every((c) => c.ok)
return {
  module: module,
  ok: ok,
  checks: checks,
  passed_ids: (ran && ran.passed_ids) || [],
  failed_ids: (ran && ran.failed_ids) || [],
  not_run_ids: (ran && ran.not_run_ids) || [],
  report_path: 'xtemp/' + module + '/5-test-rule/5-run/report.md',
}

export const meta = {
  name: 'design_detail_parallel_lanes',
  description: '3-design-detail 双端并行执行，每阶段检查并生成问题报告',
}

const lane = (args && args.lane) || 'both'
const wantServer = lane === 'both' || lane === 'server'
const wantClient = lane === 'both' || lane === 'client'

const checks = []

// 公共准备（子 workflow）：同步身份副本 + 读 TestConfig.json Models.design
// 父流程（08）已准备时经 args.model + args.identitySynced 传入，此处不再调用（同时规避嵌套深度限制）
const DEFAULT_MODEL = 'biangfeng-gateway/deepseek-v4.1-flash-official'
let modelId = (args && args.model) || ''
if (!modelId || !(args && args.identitySynced)) {
  const prep = await workflow(
    { scriptPath: 'xc/tools/workflows/common/prepare-run.js', label: '准备运行环境' },
    { category: 'design', existingModel: modelId, skipIdentitySync: !!(args && args.identitySynced) }
  )
  if (!modelId) modelId = (prep && prep.model) || DEFAULT_MODEL
  if (!(prep && prep.identity_ok)) log('身份副本同步未生效（复制失败），沿用现有 xc_spce_info.json')
}

phase('闸门')

const gate = await agent(
  '先读取 xtemp/change.yaml 的 game_info.game_id 得到 module、game_info.client_res_id 得到 res_bundle；' +
  '运行 py -3 xc/tools/common/tool-common-check-phase.py architected 检查（退出码 0 为通过）；' +
  '若不通过，运行 py -3 xc/tools/common/tool-common-change-phase.py --set architected 把 phase 改为 architected，再跑一次 check-phase architected 确认；' +
  '返回 module、ok（最终是否为 architected）、fixed（是否执行了修复）、output（过程原文）。',
  {
    agentType: 'general',
    model: modelId,
    timeoutMs: 3600000,
    schema: {
      type: 'object',
      properties: {
        module: { type: 'string' },
        res_bundle: { type: 'string' },
        ok: { type: 'boolean' },
        fixed: { type: 'boolean' },
        output: { type: 'string' },
      },
      required: ['module', 'ok'],
    },
  }
)

const gateOk = !!(gate && gate.ok)
const module = (gate && gate.module) || 'unknown'
const resBundle = (gate && gate.res_bundle) || module
checks.push({
  phase: '闸门 architected',
  ok: gateOk,
  problems: gateOk
    ? (gate && gate.fixed ? ['已自动修复 phase 到 architected'] : [])
    : ['闸门未通过' + (gate && gate.output ? '：' + gate.output : '')],
})

const runLanes = gateOk

phase('清理旧产物')
let cleaned
if (runLanes) {
  cleaned = await agent(
    '检查目录 xtemp/' + module + '/3-design 是否存在；若存在，用 Remove-Item -LiteralPath 该目录 -Recurse -Force 删除（含所有子目录与文件）；若不存在则跳过。' +
    '删除后用 Test-Path 确认已不存在。返回 {ok, action}：action 为 deleted 或 not_exist。',
    {
      agentType: 'general',
      model: modelId,
      timeoutMs: 3600000,
      schema: {
        type: 'object',
        properties: { ok: { type: 'boolean' }, action: { type: 'string' } },
        required: ['ok', 'action'],
      },
    }
  )
}
checks.push({
  phase: '清理旧产物',
  ok: !!(cleaned && cleaned.ok),
  problems: (cleaned && cleaned.ok) ? [] : ['清理失败或 agent 未返回'],
})

phase('并行双端')

const serverSkills = [
  '1-design-detail-data-skill',
  '2-design-detail-core-skill',
  '3-design-detail-step-skill',
  '4-design-detail-logic-skill',
  '6-design-detail-check-skill',
]
const clientSkills = [
    '0-design-detail-client-stage-skill',
    '1-design-detail-client-define-skill',
    '2-design-detail-client-game-data-skill',
    '3-design-detail-client-protocol-skill',
    '6-design-detail-client-interaction-skill',
    '5-design-detail-client-cmd-skill',
    '7-design-detail-client-check-skill',
]

const skillDir = (laneName, skill) =>
  'skills/3-design/' + laneName + '/' + skill
const skillMdPath = (laneName, skill) =>
  skillDir(laneName, skill) + '/SKILL.md'

const runSkill = async (laneName, skill) => {
  const md = skillMdPath(laneName, skill)
  const dir = skillDir(laneName, skill)
  const r = await agent(
    'module=' + module + '\n' +
    '入口文件（Read 工具，path 原样粘贴，只这一份）：' + md + '\n' +
    '同目录 yaml / agents：' + dir + '/references/yaml/ 与 ' + dir + '/agents/\n' +
    '【执行】\n' +
    '1. 用 Read 打开入口文件，按其中步骤做完（读同目录 yaml，按 modules[] 派 Task / 写文件）。\n' +
    '2. 入口 Read 失败 = 本步失败并停手。禁止另找目录、禁止改路径编号、禁止用检索定位入口。\n' +
    '3. 做完后校验说明书声明的产物存在、非空、无 TBD/占位。失败即停。\n' +
    '【禁止】mark_phase / 跑另一端 / 再开 cmd。\n' +
    '【返回】用 schema 返回 {ok, summary, problems}：ok=是否完成；summary=一句话；problems=问题清单（无则空数组）。',
    {
      agentType: 'general',
      model: modelId,
      timeoutMs: 3600000,
      label: laneName + ' ' + skill,
      schema: {
        type: 'object',
        properties: {
          ok: { type: 'boolean' },
          summary: { type: 'string' },
          problems: { type: 'array', items: { type: 'string' } },
        },
        required: ['ok', 'summary'],
      },
    }
  )
  checks.push({
    phase: laneName + ' ' + skill,
    ok: !!(r && r.ok),
    problems: (r && r.problems) || (r ? [] : ['子 skill agent 返回 null（可恢复失败）']),
  })
  return r
}

const runLane = async (laneName, skills) => {
  const results = []
  for (const skill of skills) {
    const r = await runSkill(laneName, skill)
    results.push(r)
    if (!r || !r.ok) break
  }
  return results
}

let laneResults = {}
if (runLanes) {
  const thunks = []
  const order = []
  if (wantServer) { thunks.push(() => runLane('server', serverSkills)); order.push('server') }
  if (wantClient) { thunks.push(() => runLane('client', clientSkills)); order.push('client') }
  const results = await parallel(thunks)
  order.forEach((name, i) => { laneResults[name] = results[i] })
} else {
  checks.push({ phase: '并行双端', ok: false, problems: ['闸门未通过，跳过双端'] })
}

phase('产物闸门')

let valve
if (runLanes) {
  valve = await agent(
    '对 module=' + module + ' 执行产物闸门：\n' +
    '1) 若跑了 server 端：先运行 py -3 skills/3-design-detail/6-design-detail-check-skill/scripts/tool-dd-check-blueprint.py --module-dir xtemp/' + module + '，' +
    '以其退出码与输出为权威（非 0 或存在缺口即失败）；该工具按 step_roster / dd_init 动态推导 server 端文件清单（禁止使用任何写死的 dd_step_* 清单），' +
    '再逐个确认其清单内文件存在、非空。\n' +
    '2) 若跑了 client 端：先运行 py -3 skills/3-design-detail/7-design-detail-client-check-skill/scripts/tool-client-check.py --module-dir xtemp/' + module + '，' +
    '以其退出码与报告为权威（非 0 或存在缺口即失败）；报告在 3-design/runtime/client_check_gaps.md。' +
    '禁止再列写死的 M-client-*.md 清单。\n' +
    '3) 占位判定：只在存在真正未填的占位时才记为问题，例如 TBD / ??? / 待补充 / {{ }} 作为待填值出现；' +
    '以下不算问题：否定式声明行（如"- 无 TBD / ? / 未确认"这类交卷锚点行）、以及"禁止使用 TBD/???/未确认"这类规则描述行。\n' +
    '返回 {ok, problems[]}。',
    {
      agentType: 'general',
      model: modelId,
      timeoutMs: 3600000,
      schema: {
        type: 'object',
        properties: { ok: { type: 'boolean' }, problems: { type: 'array', items: { type: 'string' } } },
        required: ['ok'],
      },
    }
  )
}
checks.push({
  phase: '产物闸门',
  ok: !!(valve && valve.ok),
  problems: (valve && valve.problems) || (valve ? [] : ['产物闸门 agent 未返回结果']),
})

phase('测试设计')

let designed
if (checks.every(c => c.ok)) {
  designed = await agent(
    '对 module=' + module + ' 执行测试设计，直到 specified：\n' +
    '1) 读取 skills/3-design-detail/test-design-skill/references/yaml/design.yaml，按 phases / nodes 顺序执行 test-design-skill，从 1-source 做到 7-check。\n' +
    '2) 只写 3-design/test/ 与 3-design/runtime/test/。禁止写出稿、造数或 fixtures。\n' +
    '3) 跑 python3 xc/tools/xc-test/cli.py check --module ' + module + '。退出码 0，且 3-design/runtime/test/7-check/status.json 与 3-design/test/7-check/PLAN.md 都在，才算通过。\n' +
    '未 specified 不得写 detailed。返回 {ok, problems[]}。',
    {
      agentType: 'general',
      model: modelId,
      timeoutMs: 3600000,
      schema: {
        type: 'object',
        properties: { ok: { type: 'boolean' }, problems: { type: 'array', items: { type: 'string' } } },
        required: ['ok'],
      },
    }
  )
} else {
  designed = { ok: false, problems: ['前序阶段有失败，未跑测试设计'] }
}
checks.push({
  phase: '测试设计',
  ok: !!(designed && designed.ok),
  problems: (designed && designed.problems) || (designed ? [] : ['测试设计 agent 未返回结果']),
})

phase('写 phase')

const allOk = checks.every(c => c.ok)
const closeLane = (lane === 'server' || lane === 'client' || lane === 'both') ? lane : 'both'
let wrote
if (allOk) {
  wrote = await agent(
    '测试设计已 specified。运行 py -3 xc/tools/common/tool-common-phase-gate.py --module ' + module + ' --stage 3-design --lane ' + closeLane + ' --set-phase。退出码 0 才算写入 detailed。禁止 mark_phase，禁止直接改 change.yaml。返回 {ok}。',
    { agentType: 'general', model: modelId, timeoutMs: 3600000, schema: { type: 'object', properties: { ok: { type: 'boolean' } }, required: ['ok'] } }
  )
} else {
  wrote = { ok: false }
}
checks.push({
  phase: '写 phase detailed',
  ok: !!(wrote && wrote.ok),
  problems: (wrote && wrote.ok) ? [] : ['前序阶段有失败，未写 phase'],
})

phase('生成报告')

const reportPath = 'xtemp/' + module + '/3-design/3-design-result-report.md'
const report = await agent(
  '根据以下各阶段检查结果生成 markdown 报告并写到 ' + reportPath + '：\n' +
  '模块 module=' + module + '，lane=' + lane + '\n' +
  '检查结果 JSON：\n' + JSON.stringify(checks, null, 2) + '\n' +
  '报告要求：\n' +
  '- 标题：design-detail 双端并行执行报告\n' +
  '- 用 PowerShell (Get-Date).ToString("yyyy-MM-dd HH:mm:ss") 取当前时间作为生成时间（应为北京时间 UTC+8）；若系统时区非 UTC+8，用 [System.TimeZoneInfo]::ConvertTimeBySystemTimeZoneId 转到 China Standard Time\n' +
  '- 各阶段状态表（阶段 / 是否通过 / 问题数）\n' +
  '- 问题清单按阶段分组列出\n' +
  '- 总结：全部通过 or 存在失败，并统计通过/失败阶段数\n' +
  '用中文。返回 {path, ok}。',
  {
    agentType: 'general',
    model: modelId,
    timeoutMs: 3600000,
    schema: {
      type: 'object',
      properties: { path: { type: 'string' }, ok: { type: 'boolean' } },
      required: ['path'],
    },
  }
)

phase('提交产物到 InputDir')

const configPath = (args && args.configPath) || 'xc/tools/workflows\\TestConfig.json'
const srcDir = 'xtemp/' + module + '/3-design'
const fguiProjSrc = 'xcodeDev/game/client/fgui_game/fgui_game_' + resBundle
const fguiPubSrc = 'xcodeDev/game/client/assets/' + resBundle + '/fgui'

let fguiSteps = ''
if (wantClient) {
  fguiSteps =
    '4) 复制 FGUI 编辑器工程：源 ' + fguiProjSrc + '，目标 <InputDir>/3-design/fgui_game_' + module + '；' +
    '用 Test-Path 检查源目录是否存在；若存在，先 Remove-Item 目标（若存在）-Recurse -Force，' +
    '再 Copy-Item -LiteralPath ' + fguiProjSrc + ' -Destination <InputDir>/3-design/fgui_game_' + module + ' -Recurse -Force；' +
    '复制后 Remove-Item <InputDir>/3-design/fgui_game_' + module + '/.objs -Recurse -Force -ErrorAction SilentlyContinue（删除构建缓存）；' +
    '若源目录不存在则跳过此步。' +
    '5) 复制 FGUI 发布产物：源 ' + fguiPubSrc + '，目标 <InputDir>/3-design/fgui_published；' +
    '用 Test-Path 检查源目录是否存在；若存在，先 Remove-Item 目标（若存在）-Recurse -Force，' +
    '再 Copy-Item -LiteralPath ' + fguiPubSrc + ' -Destination <InputDir>/3-design/fgui_published -Recurse -Force；' +
    '若源目录不存在则跳过此步。'
}

let pushed
if (runLanes) {
  pushed = await agent(
    '读取文件 ' + configPath + ' 取 InputDir 字段值（相对仓库根或绝对路径，字段名 InputDir）；' +
    '把产物目录 ' + srcDir + ' 覆盖到该 InputDir 下的 3-design：' +
    '1) 若 InputDir/3-design 已存在，用 Remove-Item -LiteralPath <InputDir>/3-design -Recurse -Force 删除；' +
    '2) 用 Copy-Item -LiteralPath ' + srcDir + ' -Destination <InputDir>/3-design -Recurse -Force 整体复制；' +
    '3) 用 Get-ChildItem <InputDir>/3-design 列出顶层条目确认。' +
    fguiSteps +
    '然后在该 InputDir 执行 git 提交并推送：' +
    'a) git -C <InputDir> add -A；' +
    'b) 用 PowerShell $t=(Get-Date).ToString("yyyy-MM-dd HH:mm:ss") 取北京时间；' +
    'c) git -C <InputDir> commit -m "design-detail 产物提交 $t module=' + module + ' lane=' + lane + '"；若输出含 "nothing to commit" 表示无差异，视为成功并跳过 d)；' +
    'd) git -C <InputDir> push；' +
    '返回 {ok, output}：output 含复制与 git 输出摘要。',
    {
      agentType: 'general',
      model: modelId,
      timeoutMs: 3600000,
      schema: {
        type: 'object',
        properties: { ok: { type: 'boolean' }, output: { type: 'string' } },
        required: ['ok'],
      },
    }
  )
}
checks.push({
  phase: '提交产物到 InputDir',
  ok: !!(pushed && pushed.ok),
  problems: (pushed && pushed.ok) ? [] : ['提交产物失败或 agent 未返回'],
})

return { module: module, checks: checks, report: report, pushed: pushed }

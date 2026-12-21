// 1-spec（spec-clarify）阶段编排：三步串行（原文 manifest → 8 类两轮提取 → 检查修复闭环）
// 三步各自为子 workflow，经 workflow() 原语直接调用（不走 skill）：
//   spec/01-source-split.js  spec/02-extract.js  spec/03-check.js
// 清理阶段只删 1-spec 产物、保留需求原文；产物闸门通过后写 phase=checked，
// 生成报告并把产物覆盖提交到 InputDir
// 路径可经 args.configPath 覆盖，缺省使用约定路径（满足可确定性重放）

export const meta = {
  name: 'spec_clarify_parallel_lanes',
  description: '1-spec 三步串行执行（原文manifest→8类两轮提取→检查修复闭环），产物闸门后写 phase=checked 并提交产物到 InputDir',
}

const configPath = (args && args.configPath) || 'xc/tools/workflows\\TestConfig.json'
const checks = []

// 公共准备（子 workflow）：同步身份副本 + 读 TestConfig.json Models.spec，解析后透传给三个子 workflow
// 父流程已准备时经 args.model + args.identitySynced 传入，此处不再调用（同时规避嵌套深度限制）
const DEFAULT_MODEL = 'biangfeng-gateway/deepseek-v4.1-flash-official'
let modelId = (args && args.model) || ''
if (!modelId || !(args && args.identitySynced)) {
  const prep = await workflow(
    { scriptPath: 'xc/tools/workflows/common/prepare-run.js', label: '准备运行环境' },
    { category: 'spec', existingModel: modelId, skipIdentitySync: !!(args && args.identitySynced) }
  )
  if (!modelId) modelId = (prep && prep.model) || DEFAULT_MODEL
  if (!(prep && prep.identity_ok)) log('身份副本同步未生效（复制失败），沿用现有 xc_spce_info.json')
}

phase('闸门')

const gate = await agent(
  '读取 xtemp/change.yaml：game_info.game_id 记为 module，project_profile 记为 profile，spec_info.spec_path 记为 spec_path。\n' +
  '然后确认需求源目录可定位：\n' +
  '1) 若 spec_path 为绝对路径，直接用 Test-Path 检查；\n' +
  '2) 若为相对路径，先相对当前工作目录解析；仍不存在则读取 ' + configPath + ' 的 InputDir 字段，分别尝试 InputDir 拼接 spec_path 与 InputDir 下的 1-spec；\n' +
  '3) 定位到的目录需存在且内含至少 1 个 .md 文件（用 Get-ChildItem 确认）。\n' +
  '返回 {module, profile, spec_path, resolved_dir, ok, output}：ok = module 非空且需求源目录定位成功；resolved_dir 为定位到的需求源目录绝对路径；output 为过程原文。',
  {
    agentType: 'general',
    model: modelId,
    schema: {
      type: 'object',
      properties: {
        module: { type: 'string' },
        profile: { type: 'string' },
        spec_path: { type: 'string' },
        resolved_dir: { type: 'string' },
        ok: { type: 'boolean' },
        output: { type: 'string' },
      },
      required: ['module', 'ok'],
    },
  }
)

const gateOk = !!(gate && gate.ok)
const module = (gate && gate.module) || 'unknown'
const profile = (gate && gate.profile) || 'unknown'
checks.push({
  phase: '闸门 需求源',
  ok: gateOk,
  problems: gateOk ? [] : ['闸门未通过' + (gate && gate.output ? '：' + gate.output : '')],
})

const runLanes = gateOk

phase('清理旧产物')

let cleaned
if (runLanes) {
  cleaned = await agent(
    '清理 module=' + module + ' 的 1-spec 旧产物，基准目录 xtemp/' + module + '/1-spec；目录不存在则返回 action=not_exist。\n' +
    '只删除以下产物项，其余文件一律保留（目录内其它 .md 是需求原文，禁止删除）：\n' +
    '1) source_manifest.json；\n' +
    '2) spec_basic.md、spec_config.md、spec_flow.md、spec_play.md、spec_fan.md、spec_hu.md、spec_settle.md、spec_ui.md；\n' +
    '3) spec_check_report.md 与 1-spec-result-report.md；\n' +
    '4) runtime 目录与 .orchestration 目录（各自整个删除）。\n' +
    '每项先 Test-Path 判断存在再删；删除用 Remove-Item -LiteralPath <路径> -Recurse -Force。\n' +
    '完成后用 Get-ChildItem 列出 1-spec 剩余顶层条目，确认需求原文仍在。\n' +
    '返回 {ok, action, remaining}：action 为 cleaned 或 not_exist；remaining 为剩余顶层条目名数组。',
    {
      agentType: 'general',
      model: modelId,
      schema: {
        type: 'object',
        properties: {
          ok: { type: 'boolean' },
          action: { type: 'string' },
          remaining: { type: 'array', items: { type: 'string' } },
        },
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

phase('串行执行三步（子 workflow）')

const subFlows = [
  { scriptPath: 'xc/tools/workflows/spec/01-source-split.js', label: 'source-split' },
  { scriptPath: 'xc/tools/workflows/spec/02-extract.js', label: 'extract' },
  { scriptPath: 'xc/tools/workflows/spec/03-check.js', label: 'check' },
]

const subArgs = {
  module: module,
  profile: profile,
  docDir: (gate && gate.resolved_dir) || '',
  model: modelId,
  identitySynced: true,
}

let subResults = []
if (runLanes) {
  for (const sub of subFlows) {
    let r = null
    try {
      r = await workflow({ scriptPath: sub.scriptPath, label: sub.label }, subArgs)
    } catch (err) {
      r = { ok: false, problems: ['子 workflow 异常：' + String((err && err.message) || err)] }
    }
    subResults.push(r)
    checks.push({
      phase: '1-spec ' + sub.label,
      ok: !!(r && r.ok),
      problems: (r && r.problems) || (r ? [] : ['子 workflow 未返回结果']),
    })
    if (!r || !r.ok) break
  }
} else {
  checks.push({ phase: '串行执行三步', ok: false, problems: ['闸门未通过，跳过执行'] })
}

phase('产物闸门')

const specFiles = [
  'spec_basic.md', 'spec_config.md', 'spec_flow.md', 'spec_play.md',
  'spec_fan.md', 'spec_hu.md', 'spec_settle.md', 'spec_ui.md',
]

let valve
if (runLanes) {
  valve = await agent(
    '对 module=' + module + ' 执行 1-spec 产物闸门（路径前缀 xtemp/' + module + '/1-spec/）：\n' +
    '1) source_manifest.json 存在、非空且为合法 JSON，能解析出非空 files 数组；\n' +
    '2) 以下八份文件存在、非空：' + specFiles.join('、') + '；空类允许仅含“本类无需求”标记；\n' +
    '3) spec_check_report.md 与 runtime/spec_check/mechanical.md 存在、非空；\n' +
    '4) 占位判定：只在存在真正未填的占位时才记为问题，例如 TBD / ??? / 待补充 / {{ }} 作为待填值出现；' +
    '以下不算问题：否定式声明行（如“无 TBD / 未确认”这类交卷锚点行）、以及“禁止使用 TBD/未确认”这类规则描述行。\n' +
    '返回 {ok, problems[]}。',
    {
      agentType: 'general',
      model: modelId,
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

phase('写 phase')

const allOk = checks.every(c => c.ok)
let wrote
if (allOk) {
  wrote = await agent(
    '所有阶段已通过。运行 py -3 xc/tools/common/tool-common-change-phase.py --set checked 把 phase 写为 checked，并复检确认。返回 {ok}。',
    {
      agentType: 'general',
      model: modelId,
      schema: { type: 'object', properties: { ok: { type: 'boolean' } }, required: ['ok'] },
    }
  )
} else {
  wrote = { ok: false }
}
checks.push({
  phase: '写 phase checked',
  ok: !!(wrote && wrote.ok),
  problems: (wrote && wrote.ok) ? [] : ['前序阶段有失败，未写 phase'],
})

phase('生成报告')

const reportPath = 'xtemp/' + module + '/1-spec/1-spec-result-report.md'
const report = await agent(
  '根据以下各阶段检查结果生成 markdown 报告并写到 ' + reportPath + '（目录不存在则先创建）：\n' +
  '模块 module=' + module + '，project_profile=' + profile + '\n' +
  '检查结果 JSON：\n' + JSON.stringify(checks, null, 2) + '\n' +
  '报告要求：\n' +
  '- 标题：spec-clarify 串行执行报告\n' +
  '- 用 PowerShell (Get-Date).ToString("yyyy-MM-dd HH:mm:ss") 取当前时间作为生成时间（应为北京时间 UTC+8）；若系统时区非 UTC+8，用 [System.TimeZoneInfo]::ConvertTimeBySystemTimeZoneId 转到 China Standard Time\n' +
  '- 各阶段状态表（阶段 / 是否通过 / 问题数）\n' +
  '- 问题清单按阶段分组列出\n' +
  '- 总结：全部通过 or 存在失败，并统计通过/失败阶段数\n' +
  '用中文。返回 {path, ok}。',
  {
    agentType: 'general',
    model: modelId,
    schema: {
      type: 'object',
      properties: { path: { type: 'string' }, ok: { type: 'boolean' } },
      required: ['path'],
    },
  }
)

phase('提交产物到 InputDir')

const srcDir = 'xtemp/' + module + '/1-spec'
let pushed
if (allOk) {
  pushed = await agent(
    '读取文件 ' + configPath + ' 取 InputDir 字段值（相对仓库根或绝对路径，字段名 InputDir）；' +
    '把产物目录 ' + srcDir + ' 覆盖到该 InputDir 下的 1-spec：' +
    '1) 若 InputDir/1-spec 已存在，用 Remove-Item -LiteralPath <InputDir>/1-spec -Recurse -Force 删除；' +
    '2) 用 Copy-Item -LiteralPath ' + srcDir + ' -Destination <InputDir>/1-spec -Recurse -Force 整体复制（含需求原文与产物）；' +
    '3) 用 Get-ChildItem <InputDir>/1-spec 列出顶层条目确认。' +
    '然后在该 InputDir 执行 git 提交并推送：' +
    'a) git -C <InputDir> add -A；' +
    'b) 用 PowerShell $t=(Get-Date).ToString("yyyy-MM-dd HH:mm:ss") 取北京时间；' +
    'c) git -C <InputDir> commit -m "spec-clarify 产物提交 $t module=' + module + '"；若输出含 "nothing to commit" 表示无差异，视为成功并跳过 d)；' +
    'd) git -C <InputDir> push；' +
    '返回 {ok, output}：output 含复制与 git 输出摘要。',
    {
      agentType: 'general',
      model: modelId,
      schema: {
        type: 'object',
        properties: { ok: { type: 'boolean' }, output: { type: 'string' } },
        required: ['ok'],
      },
    }
  )
} else {
  pushed = { ok: false, output: '前序阶段有失败，跳过提交' }
}
checks.push({
  phase: '提交产物到 InputDir',
  ok: !!(pushed && pushed.ok),
  problems: (pushed && pushed.ok) ? [] : [(pushed && pushed.output) || '提交产物失败或未执行'],
})

return { module: module, profile: profile, checks: checks, report: report, pushed: pushed }

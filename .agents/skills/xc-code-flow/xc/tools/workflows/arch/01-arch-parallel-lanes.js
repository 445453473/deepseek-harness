export const meta = {
  name: 'arch_parallel_lanes',
  description: '2-arch 步骤串行执行，产物闸门后写 phase=architected 并提交产物到 InputDir',
}

const configPath = (args && args.configPath) || 'xc/tools/workflows\\TestConfig.json'
const checks = []

// 公共准备（子 workflow）：同步身份副本 + 读 TestConfig.json Models.arch
// 父流程（08）已准备时经 args.model + args.identitySynced 传入，此处不再调用（同时规避嵌套深度限制）
const DEFAULT_MODEL = 'biangfeng-gateway/deepseek-v4.1-flash-official'
let modelId = (args && args.model) || ''
if (!modelId || !(args && args.identitySynced)) {
  const prep = await workflow(
    { scriptPath: 'xc/tools/workflows/common/prepare-run.js', label: '准备运行环境' },
    { category: 'arch', existingModel: modelId, skipIdentitySync: !!(args && args.identitySynced) }
  )
  if (!modelId) modelId = (prep && prep.model) || DEFAULT_MODEL
  if (!(prep && prep.identity_ok)) log('身份副本同步未生效（复制失败），沿用现有 xc_spce_info.json')
}

phase('闸门')

const gate = await agent(
  '先读取 xtemp/change.yaml 的 game_info.game_id 得到 module；' +
  '运行 py -3 xc/tools/common/tool-common-check-phase.py checked 检查（退出码 0 为通过）；' +
  '若不通过，运行 py -3 xc/tools/common/tool-common-change-phase.py --set checked 把 phase 改为 checked，再跑一次 check-phase checked 确认；' +
  '返回 module、ok（最终是否为 checked）、fixed（是否执行了修复）、output（过程原文）。',
  {
    agentType: 'general',
    model: modelId,
    schema: {
      type: 'object',
      properties: {
        module: { type: 'string' },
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
checks.push({
  phase: '闸门 checked',
  ok: gateOk,
  problems: gateOk
    ? (gate && gate.fixed ? ['已自动修复 phase 到 checked'] : [])
    : ['闸门未通过' + (gate && gate.output ? '：' + gate.output : '')],
})

const runLanes = gateOk

phase('清理旧产物')

let cleaned
if (runLanes) {
  cleaned = await agent(
    '检查目录 xtemp/' + module + '/2-arch 是否存在；若存在，用 Remove-Item -LiteralPath 该目录 -Recurse -Force 删除（含所有子目录与文件）；若不存在则跳过。' +
    '删除后用 Test-Path 确认已不存在。返回 {ok, action}：action 为 deleted 或 not_exist。',
    {
      agentType: 'general',
      model: modelId,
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

phase('串行执行概要步骤')

const skills = [
  '1-design-arch-registry-skill',
  '2-design-arch-scaffold-skill',
  '3-design-arch-other-module-skill',
  '4-design-arch-proto-skill',
  '5-design-arch-gate-skill',
]

const skillMdPath = (skill) =>
  'skills/2-arch/' + skill + '/SKILL.md'

const runSkill = async (skill) => {
  const heavy = skill.indexOf('proto') !== -1
  const r = await agent(
    '执行 design-arch 的 ' + skill + ' 子 skill。module=' + module + '\n' +
    '【必读】该子 skill 的 SKILL.md：' + skillMdPath(skill) + '\n' +
    '【执行】\n' +
    '1. 用 skill 工具加载并执行该 SKILL.md 的步骤（读其 references/yaml/*.yaml，按 modules[] 派 Task / 跑脚本 / 写文件）。\n' +
    '2. 执行后校验该 skill 声明的产物存在、非空、无 TBD/占位。失败即停。\n' +
    '【禁止】mark_phase / 跑其它 skill / 再开 cmd。\n' +
    '【返回】用 schema 返回 {ok, summary, problems}：ok=是否完成；summary=一句话；problems=问题清单（无则空数组）。',
    {
      agentType: 'general',
      model: modelId,
      timeoutMs: heavy ? 1800000 : 900000,
      label: skill,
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
    phase: skill,
    ok: !!(r && r.ok),
    problems: (r && r.problems) || (r ? [] : ['子 skill agent 返回 null（可恢复失败）']),
  })
  return r
}

let skillResults = []
if (runLanes) {
  for (const skill of skills) {
    const r = await runSkill(skill)
    skillResults.push(r)
    if (!r || !r.ok) break
  }
} else {
  checks.push({ phase: '串行执行概要步骤', ok: false, problems: ['闸门未通过，跳过执行'] })
}

phase('产物闸门')

let valve
if (runLanes) {
  valve = await agent(
    '对 module=' + module + ' 执行 2-arch 产物闸门：\n' +
    '1) 读取 xtemp/change.yaml 取 game_info.game_id(module)、game_info.logic_series(series)、game_info.logic_game(game)、project_profile(profile)；\n' +
    '2) 读取 skills/2-design-arch/4-design-arch-proto-skill/references/yaml/proto.yaml 取 code_root；\n' +
    '3) 逐个检查以下产物存在、非空、不含 TBD 或 {{ }}（路径前缀 xtemp/' + module + '/2-arch/）：\n' +
    '   hld_config.md、hld_flow.md、hld_fan.md、hld_proto.md、\n' +
    '   protocol/<series>_protocol.proto、protocol/<game>_protocol.proto（series/game 用第 1 步取到的值替换）；\n' +
    '4) 运行 py -3 skills/2-design-arch/4-design-arch-proto-skill/scripts/tool-da-validate-proto-artifacts.py --module-dir xtemp/' + module + '/2-arch --code-root <code_root> --series <series> --game <game>；\n' +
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
    '所有阶段已通过。运行 py -3 xc/tools/common/tool-common-change-phase.py --set architected 把 phase 写为 architected，并复检确认。返回 {ok}。',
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
  phase: '写 phase architected',
  ok: !!(wrote && wrote.ok),
  problems: (wrote && wrote.ok) ? [] : ['前序阶段有失败，未写 phase'],
})

phase('生成报告')

const reportPath = 'xtemp/' + module + '/2-arch/2-arch-result-report.md'
const report = await agent(
  '根据以下各阶段检查结果生成 markdown 报告并写到 ' + reportPath + '（目录不存在则先创建）：\n' +
  '模块 module=' + module + '\n' +
  '检查结果 JSON：\n' + JSON.stringify(checks, null, 2) + '\n' +
  '报告要求：\n' +
  '- 标题：design-arch 串行执行报告\n' +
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

const srcDir = 'xtemp/' + module + '/2-arch'
let pushed
if (allOk) {
  pushed = await agent(
    '读取文件 ' + configPath + ' 取 InputDir 字段值（相对仓库根或绝对路径，字段名 InputDir）；' +
    '把产物目录 ' + srcDir + ' 覆盖到该 InputDir 下的 2-arch：' +
    '1) 若 InputDir/2-arch 已存在，用 Remove-Item -LiteralPath <InputDir>/2-arch -Recurse -Force 删除；' +
    '2) 用 Copy-Item -LiteralPath ' + srcDir + ' -Destination <InputDir>/2-arch -Recurse -Force 整体复制；' +
    '3) 用 Get-ChildItem <InputDir>/2-arch 列出顶层条目确认。' +
    '然后在该 InputDir 执行 git 提交并推送：' +
    'a) git -C <InputDir> add -A；' +
    'b) 用 PowerShell $t=(Get-Date).ToString("yyyy-MM-dd HH:mm:ss") 取北京时间；' +
    'c) git -C <InputDir> commit -m "design-arch 产物提交 $t module=' + module + '"；' +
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

return { module: module, checks: checks, report: report, pushed: pushed }

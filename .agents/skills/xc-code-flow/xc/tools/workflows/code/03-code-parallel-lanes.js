export const meta = {
  name: 'code_parallel_lanes_sub',
  description: '4-code 双端并行子workflow，由父workflow调用，接收模型参数执行4-code skills并返回结果',
}

const module = (args && args.module) || 'unknown'
const lane = (args && args.lane) || 'both'
// 模型解析：args.modelId（06 对比实验显式指定）> args.model（父编排显式指定）> TestConfig.json Models.code > 默认值
// 公共准备（子 workflow）：同步身份副本 + 读 TestConfig.json Models.code
// args.modelId（06 对比实验显式指定）/ args.model（父编排指定）已给时不重复读配置
let modelId = (args && args.modelId) || (args && args.model) || ''
if (!modelId || !(args && args.identitySynced)) {
  const prep = await workflow(
    { scriptPath: 'xc/tools/workflows/common/prepare-run.js', label: '准备运行环境' },
    { category: 'code', existingModel: modelId, skipIdentitySync: !!(args && args.identitySynced) }
  )
  if (!modelId) modelId = (prep && prep.model) || 'biangfeng-gateway/deepseek-v4.1-flash-official'
  if (!(prep && prep.identity_ok)) log('身份副本同步未生效（复制失败），沿用现有 xc_spce_info.json')
}
const modelName = (args && args.modelName) || String(modelId).split('/').pop()
const ONE_HOUR_MS = 60 * 60 * 1000
const cleanBefore = (args && args.cleanBefore !== undefined) ? args.cleanBefore : true
// 是否把本轮产物按 CodeDeliver 提交到 InputDir（04-verify 的回填源）；06 多模型对比时传 false
const pushArtifacts = (args && args.pushArtifacts !== undefined) ? !!args.pushArtifacts : true

const wantServer = lane === 'both' || lane === 'server'
const wantClient = lane === 'both' || lane === 'client'

const checks = []

if (cleanBefore) {
  phase(modelName + ' 清理旧产物')
  const cleaned = await agent(
    '清理 4-code 临时产物目录，为模型 ' + modelName + ' 准备干净环境。\n' +
    '目标目录：xtemp/' + module + '/4-code\n' +
    '步骤：\n' +
    '1) 用 Test-Path 检查该目录是否存在；\n' +
    '2) 若存在，用 Get-ChildItem -LiteralPath 该目录 列出所有条目，对每个条目用 Remove-Item -LiteralPath <条目全路径> -Recurse -Force 删除；\n' +
    '3) 若不存在，用 New-Item -ItemType Directory -Force 创建；\n' +
    '4) 确认目录存在且为空（Get-ChildItem 无输出）。\n' +
    '返回 {ok, action}：action 为 cleaned / created。',
    {
      agentType: 'general',
      model: modelId,
      timeoutMs: ONE_HOUR_MS,
      label: modelName + ' 清理旧产物',
      schema: {
        type: 'object',
        properties: { ok: { type: 'boolean' }, action: { type: 'string' } },
        required: ['ok', 'action'],
      },
    }
  )
  checks.push({
    phase: modelName + ' 清理旧产物',
    ok: !!(cleaned && cleaned.ok),
    problems: (cleaned && cleaned.ok) ? [] : ['清理失败或未执行'],
  })

  if (!(cleaned && cleaned.ok)) {
    return {
      module: module,
      lane: lane,
      modelName: modelName,
      modelId: modelId,
      ok: false,
      checks: checks,
      error: '清理失败，跳过执行',
    }
  }

  // 前置还原：丢弃一批源码路径的本地修改，回到 git HEAD 干净状态，保证下一轮 4-code 从干净起点开始
  // 路径来源 = 固定路径(local-dev logic-host + 框架层) + 动态读取 TestConfig.json 的 CodeDeliver 全部 src
  phase(modelName + ' 还原源码工作区')
  const restored = await agent(
    '前置还原：丢弃一批源码路径的本地修改，回到干净起点，保证下一轮 4-code 从干净起点开始。\n' +
    '路径来源有两部分，合并去重后逐个处理：\n' +
    'A) 固定路径（始终处理）：\n' +
    '   A1) xcodeDev/game/local-dev/logic-host\n' +
    '   A2) <server_code_root>/src/<frame_dir>（读 xc/profiles/<profile>/profile.yaml 的 server.code_root 与 server.layout.frame_dir 展开）\n' +
    'B) 动态路径：读取 xc/tools/workflows/TestConfig.json，用 Get-Content -Raw -LiteralPath 该路径 | ConvertFrom-Json 解析，遍历 CodeDeliver.server.dirs、CodeDeliver.server.files、CodeDeliver.client.dirs、CodeDeliver.client.files 四个数组，取每个元素的 src 字段值（相对项目根的路径）。任一数组缺失视为空数组。TestConfig.json 读取失败则记入 problems 并 ok=false 返回。\n' +
    '对合并去重后的每个路径执行：\n' +
    '1) 用 Test-Path -LiteralPath <路径> 确认存在；不存在则记 skipped 跳过。\n' +
    '2) 判断文件或目录：Test-Path -LiteralPath <路径> -PathType Leaf 为真则文件，否则目录。\n' +
    '3) 用 git -C <目录或文件父目录> rev-parse --show-toplevel 判断 git 归属。\n' +
    '4) 在 git 仓库内（rev-parse 有输出）：\n' +
    '   目录：先用 git -C <目录> ls-files -- . 判断是否有 tracked 文件。\n' +
    '     - tracked 非空（被 git 跟踪，如 game_<series>/logic-host/<frame_dir>）：先 git -C <目录> checkout HEAD -- . 还原 tracked 修改与暂存，再 git -C <目录> clean -fd -- . 删除 untracked 文件与目录（.gitignore 忽略项不删）；复查 git -C <目录> status --porcelain -- . 必须为空。\n' +
    '     - tracked 为空（整个目录 untracked，如 assets/<client_res_id>）：不依赖 git，直接清空目录内容——Get-ChildItem -LiteralPath <目录> -Force | Remove-Item -Recurse -Force 删除目录下所有条目（保留目录本身）；复查 Get-ChildItem -LiteralPath <目录> -Force 无输出。\n' +
    '   文件：先用 git -C <父目录> ls-files -- <文件名> 判断 tracked。\n' +
    '     - tracked 非空：git -C <父目录> checkout HEAD -- <文件名> 还原；复查 git -C <父目录> status --porcelain -- <文件名> 为空。\n' +
    '     - tracked 为空（untracked 文件）：Remove-Item -LiteralPath <文件路径> -Force 直接删除；复查 Test-Path 不存在。\n' +
    '5) 不在 git 仓库内（rev-parse 无输出或报错）：\n' +
    '   目录：直接清空目录内容（同上 Get-ChildItem | Remove-Item -Recurse -Force）；复查为空。\n' +
    '   文件：不处理，记 problems 提示非 git 文件无法还原。\n' +
    '6) 任一路径复查非空或失败，写入 problems 列出路径与残留。\n' +
    '7) 全部路径达到干净（复查通过）时 ok=true。\n' +
    '返回 {ok, summary, problems, paths}：ok=是否全部干净；summary=一句话概述（含处理路径数与还原数）；problems=残留清单（无则空数组）；paths=每个路径处理结果数组，元素含 {path, kind(file/dir), mode(git/clean/skipped/failed), detail}。',
    {
      agentType: 'general',
      model: modelId,
      timeoutMs: ONE_HOUR_MS,
      label: modelName + ' 还原源码工作区',
      schema: {
        type: 'object',
        properties: {
          ok: { type: 'boolean' },
          summary: { type: 'string' },
          problems: { type: 'array', items: { type: 'string' } },
          paths: {
            type: 'array',
            items: {
              type: 'object',
              properties: {
                path: { type: 'string' },
                kind: { type: 'string' },
                mode: { type: 'string' },
                detail: { type: 'string' },
              },
              required: ['path', 'kind', 'mode'],
            },
          },
        },
        required: ['ok', 'summary'],
      },
    }
  )
  checks.push({
    phase: modelName + ' 还原源码工作区',
    ok: !!(restored && restored.ok),
    problems: (restored && restored.ok) ? [] : ((restored && restored.problems) || ['还原失败或未执行']),
  })
  if (!(restored && restored.ok)) {
    return {
      module: module,
      lane: lane,
      modelName: modelName,
      modelId: modelId,
      ok: false,
      checks: checks,
      error: '源码工作区还原失败，跳过执行',
    }
  }
}

phase(modelName + ' 并行双端')

const serverSkills = [
  '1-code-data-skill',
  '2-code-core-skill',
  '3-code-step-skill',
  '4-code-logic-skill',
  '5-code-analyze-skill',
  '6-code-compile-skill',
  '8-code-proto-migrate-skill',
]
const clientSkills = [
  '1-code-client-protocol-skill',
  '2-code-client-define-skill',
  '3-code-client-game-data-skill',
  '4-code-client-cmd-skill',
]

const skillMdPath = (laneName, skill) =>
  'skills/4-code/' + laneName + '/' + skill + '/SKILL.md'

const runSkill = async (laneName, skill) => {
  // compile 含 docker / CMake 真实编译，超时放宽到 2 小时，其余 1 小时
  const timeoutMs = skill === '6-code-compile-skill' ? 2 * ONE_HOUR_MS : ONE_HOUR_MS
  const r = await agent(
    '执行 code ' + laneName + ' 端的 ' + skill + ' 子 skill。module=' + module + '，当前对比模型=' + modelName + '\n' +
    '【必读】该子 skill 的 SKILL.md：' + skillMdPath(laneName, skill) + '\n' +
    '【执行】\n' +
    '1. 用 skill 工具加载并执行该 SKILL.md 的步骤（读其 references/yaml/*.yaml，按 modules[] 派 Task / 跑脚本 / 写代码）。\n' +
    '2. 执行后校验该 skill 声明的产物存在、非空、无 TBD/占位。失败即停。\n' +
    '【禁止】mark_phase / 跑另一端 / 再启动 run_code.py / 再开 cmd。\n' +
    '【返回】用 schema 返回 {ok, summary, problems}：ok=是否完成；summary=一句话；problems=问题清单（无则空数组）。',
    {
      agentType: 'general',
      model: modelId,
      timeoutMs: timeoutMs,
      label: modelName + ' ' + laneName + ' ' + skill,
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
    phase: modelName + ' ' + laneName + ' ' + skill,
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

const thunks = []
if (wantServer) { thunks.push(() => runLane('server', serverSkills)) }
if (wantClient) { thunks.push(() => runLane('client', clientSkills)) }
await parallel(thunks)

phase(modelName + ' 协议引用一致性检查')

// P0 确定性闸门：交付物内部协议引用必须自洽（proto 换代后共享层未迁移是最常见坏法）
// 该检查由 workflow 层强制执行，不依赖 skill 文档里的自述
const protoRefs = await agent(
  '只做一件事：在仓库根执行下面的协议引用一致性检查，把真实退出码与输出摘要返回。禁止修改任何文件、禁止跳过命令。\n' +
  '【命令】\n' +
  '  py -3 xc/tools/common/tool-common-check-proto-refs.py ^\n' +
  '    --series-dir <server_code_root>/src/game_<series> ^\n' +
  '    --extra-proto-dir <server_code_root>/src/<frame_dir>/protocol ^\n' +
  '    --scan-subdir common_game --scan-subdir <logic_game>_server ^\n' +
  '    --module-dir xtemp/' + module + '\n' +
  '（Windows PowerShell 请在仓库根执行；<logic_game>/<series> 读 xtemp/change.yaml 的 game_info；<server_code_root>/<frame_dir> 读 profile.yaml 的 server.code_root / server.layout.frame_dir）\n' +
  '【判定】退出码 0 = 通过；退出码 1 = 存在引用已删除/改名协议消息的代码（交付物不自洽）；退出码 2 = 参数/路径错误。\n' +
  '【返回】只返回纯 JSON：{"ok":true,"exit_code":0,"hits_count":0,"files_count":0,"detail":"输出摘要"}。ok = (exit_code==0)。\n' +
  '【最重要】整个回复必须是合法 JSON 对象，第一个字符 {，最后一个字符 }，禁止前置文字与 markdown 围栏。',
  {
    agentType: 'general',
    model: modelId,
    timeoutMs: ONE_HOUR_MS,
    label: modelName + ' 协议引用一致性检查',
    schema: {
      type: 'object',
      properties: {
        ok: { type: 'boolean' },
        exit_code: { type: 'number' },
        hits_count: { type: 'number' },
        files_count: { type: 'number' },
        detail: { type: 'string' },
      },
      required: ['ok', 'exit_code'],
    },
  }
)

const protoRefsOk = !!(protoRefs && protoRefs.exit_code === 0)
checks.push({
  phase: modelName + ' 协议引用一致性',
  ok: protoRefsOk,
  problems: protoRefsOk
    ? []
    : ['协议引用一致性检查未通过（exit=' + ((protoRefs && protoRefs.exit_code) !== undefined ? protoRefs.exit_code : 'null') +
       '，命中 ' + ((protoRefs && protoRefs.hits_count) || 0) + ' 处 / ' + ((protoRefs && protoRefs.files_count) || 0) + ' 文件）：' +
       ((protoRefs && protoRefs.detail) || '交付物协议引用不自洽，需按新 proto 迁移共享层')],
})

phase(modelName + ' 产物闸门')
const skillChecks = checks.filter(c =>
  c.phase.startsWith(modelName + ' server ') || c.phase.startsWith(modelName + ' client ')
)
const valveOk = skillChecks.length > 0 && skillChecks.every(c => c.ok) && protoRefsOk
checks.push({
  phase: modelName + ' 产物闸门',
  ok: valveOk,
  problems: valveOk
    ? []
    : skillChecks.filter(c => !c.ok).map(c => c.phase + '：' + ((c.problems || []).join('；') || '未通过')),
})

// ==================== 提交产物到 InputDir ====================
// 04-verify 的「同步交付代码」从 InputDir/4-code 回填工作区，故本步必须先把本轮产物推过去
phase(modelName + ' 提交产物到 InputDir')

let pushed
if (!pushArtifacts) {
  pushed = { ok: true, output: 'pushArtifacts=false，跳过提交', problems: [] }
} else if (!valveOk) {
  pushed = { ok: false, output: '产物闸门未通过，跳过提交', problems: ['产物闸门未通过，跳过提交'] }
} else {
  pushed = await agent(
    '按 TestConfig.json 的 CodeDeliver 映射把本轮 4-code 产物覆盖提交到 InputDir：\n' +
    '1) 读取文件 xc/tools/workflows/TestConfig.json，用 Get-Content -Raw -LiteralPath 该路径 | ConvertFrom-Json 解析；取 InputDir 字段值（相对仓库根或绝对路径）与 CodeDeliver.server.dirs、CodeDeliver.server.files、CodeDeliver.client.dirs、CodeDeliver.client.files 四个数组；任一数组缺失视为空数组，InputDir 缺失直接返回 ok=false；\n' +
     '2) 逐项处理每个元素的 src（工作区相对路径）与 dest（InputDir 下相对路径，形如 4-code/server/src/game_<series>）：\n' +
    '   a) 用 Test-Path -LiteralPath <src> 校验源存在；不存在则记入 missing 并继续下一项（不得静默跳过，源缺失最终 ok=false）；\n' +
    '   b) 若 <InputDir>\\<dest> 已存在，用 Remove-Item -LiteralPath <InputDir>\\<dest> -Recurse -Force 删除；\n' +
    '   c) 用 Copy-Item -LiteralPath <src> -Destination <InputDir>\\<dest> -Recurse -Force 覆盖复制（dest 父目录不存在时先 New-Item -ItemType Directory -Force）；\n' +
    '   d) 用 Test-Path 复检 <InputDir>\\<dest> 存在；\n' +
    '3) 用 Get-ChildItem <InputDir>\\4-code 列出顶层条目确认；\n' +
    '4) 在 InputDir 执行 git 提交并推送：\n' +
    '   a) git -C <InputDir> add -A；\n' +
    '   b) 用 PowerShell $t=(Get-Date).ToString("yyyy-MM-dd HH:mm:ss") 取北京时间；\n' +
    '   c) git -C <InputDir> commit -m "4-code 产物提交 $t module=' + module + ' model=' + modelName + '"；若输出含 "nothing to commit" 表示无差异，视为成功并跳过 d)；\n' +
    '   d) git -C <InputDir> push；\n' +
    '返回 {ok, output, problems}：ok=所有 src 均存在且复制成功；missing 项写入 problems；output 含复制与 git 输出摘要。',
    {
      agentType: 'general',
      model: modelId,
      timeoutMs: ONE_HOUR_MS,
      label: modelName + ' 提交产物到 InputDir',
      schema: {
        type: 'object',
        properties: {
          ok: { type: 'boolean' },
          output: { type: 'string' },
          problems: { type: 'array', items: { type: 'string' } },
        },
        required: ['ok'],
      },
    }
  )
}
checks.push({
  phase: modelName + ' 提交产物到 InputDir',
  ok: !!(pushed && pushed.ok),
  problems: (pushed && pushed.ok)
    ? []
    : ((pushed && pushed.problems) || [(pushed && pushed.output) || '提交产物失败或未执行']),
})

return {
  module: module,
  lane: lane,
  modelName: modelName,
  modelId: modelId,
  ok: valveOk && !!(pushed && pushed.ok),
  checks: checks,
  pushed: pushed,
}

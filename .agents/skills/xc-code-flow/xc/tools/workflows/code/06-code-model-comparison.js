export const meta = {
  name: 'code_model_comparison',
  description: '4-code 多模型对比父workflow，串行调用子workflow跑 deepseek/gpt/claude 三个模型，归档产物并生成含耗时和token的对比报告',
}

const lane = (args && args.lane) || 'both'
const configPath = (args && args.configPath) || 'xc/tools/workflows\\TestConfig.json'

// 公共准备（子 workflow）：同步身份副本 + 读 TestConfig.json Models.code
// 仅管本编排自身的 agent；三个对比实验模型仍用下方 models 数组（经 args.modelId 传给 03）
let defaultModel = (args && args.model) || ''
if (!defaultModel || !(args && args.identitySynced)) {
  const prep = await workflow(
    { scriptPath: 'xc/tools/workflows/common/prepare-run.js', label: '准备运行环境' },
    { category: 'code', existingModel: defaultModel, skipIdentitySync: !!(args && args.identitySynced) }
  )
  if (!defaultModel) defaultModel = (prep && prep.model) || 'biangfeng-gateway/deepseek-v4.1-flash-official'
  if (!(prep && prep.identity_ok)) log('身份副本同步未生效（复制失败），沿用现有 xc_spce_info.json')
}

const parseJsonLoose = (text) => {
  if (typeof text !== 'string') return text || null
  const t = text.trim()
  const fence = t.match(/```(?:json)?\s*([\s\S]*?)```/)
  const body = (fence ? fence[1] : t).trim()
  const tryParse = (s) => { try { return JSON.parse(s) } catch (e) { return null } }
  const direct = tryParse(body)
  if (direct) return direct
  const start = body.indexOf('{')
  const end = body.lastIndexOf('}')
  if (start !== -1 && end > start) return tryParse(body.slice(start, end + 1))
  return null
}

const models = [
  { id: 'biangfeng-gateway/deepseek-v4.1-flash-official', name: 'deepseek', dir: 'deepseek-v4.1-flash-official' },
  { id: 'biangfeng-gateway/gpt-5.6-terra', name: 'gpt', dir: 'gpt-5.6-terra' },
  { id: 'biangfeng-gateway/claude-sonnet-4-6', name: 'claude', dir: 'claude-sonnet-4-6' },
]

const subWorkflowPath = 'xc/tools/workflows/code/03-code-parallel-lanes.js'

const forceRerun = !!((args && args.forceRerun))

const taskTimeoutMs = 3600000
const subWorkflowTimeoutMs = 28800000

const checks = []
const modelResults = {}

phase('闸门')

const gate = await agent(
  '先读取 xtemp/change.yaml 的 game_info.game_id 得到 module；' +
  '运行 py -3 xc/tools/common/tool-common-check-phase.py detailed 检查（退出码 0 为通过）；' +
  '若不通过，运行 py -3 xc/tools/common/tool-common-change-phase.py --set detailed 把 phase 改为 detailed，再跑一次 check-phase detailed 确认；' +
  '返回 module、ok（最终是否为 detailed）、fixed（是否执行了修复）、output（过程原文）。',
  {
    agentType: 'general',
    model: defaultModel,
    timeoutMs: taskTimeoutMs,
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
  phase: '闸门 detailed',
  ok: gateOk,
  problems: gateOk
    ? (gate && gate.fixed ? ['已自动修复 phase 到 detailed'] : [])
    : ['闸门未通过' + (gate && gate.output ? '：' + gate.output : '')],
})

phase('同步前序产物')
let synced
if (gateOk) {
  synced = await agent(
    '读取文件 ' + configPath + ' 的 JSON，取 InputDir 字段（字段名严格为 InputDir），得到源根目录（原样取值，不要加引号或说明）。\n' +
    '目标根目录 TargetRoot = xtemp/' + module + '\n' +
    '需要对子目录 1-spec、2-arch、3-design 逐个执行覆盖（以防前序阶段产物不一致导致 4-code 生成错误代码）：\n' +
    '1) 若 TargetRoot\\<子目录> 已存在，用 Remove-Item -LiteralPath <目标子目录> -Recurse -Force 删除；\n' +
    '2) 用 Copy-Item -LiteralPath <InputDir>\\<子目录> -Destination <TargetRoot>\\<子目录> -Recurse -Force 把源整体复制过去；\n' +
    '3) 覆盖完成后用 Get-ChildItem 列出每个 TargetRoot\\<子目录> 的顶层条目，确认内容已更新。\n' +
    '若某个源子目录不存在，应明确报错并停止，不要静默跳过。\n' +
    '返回 {ok, output}：output 含各子目录顶层条目数量摘要。',
    {
      agentType: 'general',
      model: defaultModel,
      timeoutMs: taskTimeoutMs,
      label: '同步前序产物',
      schema: {
        type: 'object',
        properties: { ok: { type: 'boolean' }, output: { type: 'string' } },
        required: ['ok'],
      },
    }
  )
} else {
  synced = { ok: false, output: '闸门未通过，跳过同步' }
}
checks.push({
  phase: '同步前序产物',
  ok: !!(synced && synced.ok),
  problems: (synced && synced.ok) ? [] : [(synced && synced.output) || '同步前序产物失败或未执行'],
})

const runLanes = gateOk && !!(synced && synced.ok)

phase('脚手架补齐')

let scaffolded
if (runLanes && (lane === 'both' || lane === 'client')) {
  scaffolded = await agent(
    '客户端脚手架补齐：从模板目录 merge 复制缺失的 script 文件到目标游戏目录。\n' +
    '步骤：\n' +
    '1. 读取 doc/xc_spce_info.json，取 game_info.game_id、game_info.game_key 和 game_info.client_res_id（客户端 bundle，禁止用 game_id 代替）\n' +
    '1.1 读取 xtemp/change.yaml，取 project_info.template_id（缺失/空 → 10001）与 project_info.client_code_root\n' +
    '2. 派生 token 映射：\n' +
    '   - "<template_id>" 替换为 client_res_id（客户端 bundle，如 42320）\n' +
    '   - "10001" 替换为 client_res_id（template_id 不是 10001 时保留该兼容替换）\n' +
    '   - "Xxx" 替换为 game_key 首字母大写（如 xueZhan → XueZhan）\n' +
    '   - "xxx" 替换为 game_key 全小写（如 xueZhan → xuezhan）\n' +
    '3. 源目录：<client_code_root>/assets/<template_id>/script；该目录不存在时降级 <client_code_root>/assets/10001/script\n' +
    '4. 目标目录：<client_code_root>/assets/<client_res_id>/script\n' +
    '5. 递归遍历源目录下所有文件（含子目录 control/config/data/layer/component/protocol 等）：\n' +
    '   a) 对相对路径的每段做 token 替换得到目标相对路径\n' +
    '      例：control/XxxSoundController.ts → control/XueZhanSoundController.ts\n' +
    '      例：layer/XxxMahBackView.ts → layer/XueZhanMahBackView.ts\n' +
    '   b) 用 Test-Path 检查目标文件是否存在：\n' +
    '      - 已存在 → 跳过，记录到 skipped 列表\n' +
    '      - 不存在 → 读取源文件内容（UTF-8），对文本做 token 替换后写入目标\n' +
    '        （二进制扩展名 .png/.bin/.fairy/.atlas/.bytes 等直接复制不替换内容）\n' +
    '        同时检查对应的 .meta 文件是否存在并一并复制（同样做 token 替换）\n' +
    '      确保目标子目录存在（New-Item -ItemType Directory -Force）\n' +
    '6. 返回 {ok, copied: [已复制文件名列表], skipped: [已跳过文件名列表]}\n' +
    '注意：只复制目标不存在的文件，已有文件一律不覆盖。',
    {
      agentType: 'general',
      model: defaultModel,
      timeoutMs: taskTimeoutMs,
      label: '脚手架补齐',
      schema: {
        type: 'object',
        properties: {
          ok: { type: 'boolean' },
          copied: { type: 'array', items: { type: 'string' } },
          skipped: { type: 'array', items: { type: 'string' } },
        },
        required: ['ok'],
      },
    }
  )
} else {
  scaffolded = { ok: true, copied: [], skipped: [], skipped_reason: '非 client lane 或前序未通过' }
}
checks.push({
  phase: '脚手架补齐',
  ok: !!(scaffolded && scaffolded.ok),
  problems: (scaffolded && scaffolded.ok)
    ? ((scaffolded.copied && scaffolded.copied.length > 0)
       ? ['补齐 ' + scaffolded.copied.length + ' 个文件: ' + scaffolded.copied.join(', ')]
       : ['无需补齐或非 client lane'])
    : ['脚手架补齐失败或 agent 未返回'],
})

phase('模板态重置')

let templateReset
if (runLanes) {
  templateReset = await agent(
    '把 code_root 上被 4-code 生成物污染的目标目录恢复到模板态，作为多模型对比的共同起点。\n' +
    '执行：py -3 xc/tools/test-verify/deploy_template.py\n' +
    '该脚本默认 template-dir=xtemp/4-code-template，按映射强制覆盖（先删目标，再整目录复制）：\n' +
    '  server/CMakeLists.txt -> mahjong_server/CMakeLists.txt\n' +
    '  server/src/game_scmj    -> mahjong_server/src/game_scmj\n' +
    '  client/42272            -> client/assets/42272\n' +
    '先跑一次 py -3 xc/tools/test-verify/deploy_template.py --dry-run 查看映射，再正式执行。\n' +
    '执行后逐条用 Test-Path 确认目标存在，并用 (Get-ChildItem 目标 -Recurse -File).Count 记录条目数。\n' +
    '若脚本不存在或返回非 0，如实报错，不要手工伪造复制。\n' +
    '返回 {ok, output}：output 含 dry-run 与正式执行的输出摘要、各目标条目数。',
    {
      agentType: 'general',
      model: defaultModel,
      timeoutMs: taskTimeoutMs,
      label: '模板态重置',
      schema: {
        type: 'object',
        properties: { ok: { type: 'boolean' }, output: { type: 'string' } },
        required: ['ok'],
      },
    }
  )
} else {
  templateReset = { ok: false, output: '前序未通过，跳过模板态重置' }
}
checks.push({
  phase: '模板态重置',
  ok: !!(templateReset && templateReset.ok),
  problems: (templateReset && templateReset.ok) ? [] : [(templateReset && templateReset.output) || '模板态重置失败或未返回'],
})

phase('基线快照')

let baseline
if (runLanes) {
  baseline = await agent(
    '读取文件 ' + configPath + ' 的 JSON，取 CodeDeliver 字段（字段名严格为 CodeDeliver）。\n' +
    'CodeDeliver 结构：{ "server": { "dirs": [{src,dest}], "files": [{src,dest}] }, "client": { "dirs": [{src,dest}], "files": [{src,dest}] } }。\n' +
    'src 支持绝对路径或相对仓库根（当前工作目录）路径；dest 一律相对 InputDir（形如 4-code/server/src/game_scmj）。\n' +
    '本次 lane=' + lane + '，只处理需要的端（lane=server 处理 CodeDeliver.server；lane=client 处理 CodeDeliver.client；lane=both 两端都处理）。\n' +
    '基线目录：xtemp/' + module + '/4-code-baseline（不存在则 New-Item -ItemType Directory -Force 创建）。\n' +
    '映射：把每条 dest 开头的 "4-code/" 去掉，作为基线内相对路径，即 基线/server/src/game_scmj、基线/client/assets/42272、基线/server/CMakeLists.txt。\n' +
    '对每端 dirs 逐项处理：\n' +
    '1) 若基线目标已存在，Remove-Item -LiteralPath <基线目标> -Recurse -Force 删除；\n' +
    '2) 基线目标父目录不存在则 New-Item -ItemType Directory -Force 创建；\n' +
    '3) Copy-Item -LiteralPath <src> -Destination <基线目标> -Recurse -Force；\n' +
    '4) 用 (Get-ChildItem <基线目标> -Recurse -File).Count 记录条目数。\n' +
    '对每端 files 逐项处理：父目录不存在则创建；Copy-Item -LiteralPath <src> -Destination <基线目标> -Force；Test-Path <基线目标> 确认。\n' +
    '若 CodeDeliver 缺失或某端无 dirs/files，明确说明并跳过；若某个 src 不存在，如实报告该条失败。\n' +
    '返回 {ok, output}：ok=所有需要的 src 都成功快照；output 含每条 src→基线路径 与文件数。',
    {
      agentType: 'general',
      model: defaultModel,
      timeoutMs: taskTimeoutMs,
      label: '基线快照',
      schema: {
        type: 'object',
        properties: { ok: { type: 'boolean' }, output: { type: 'string' } },
        required: ['ok'],
      },
    }
  )
} else {
  baseline = { ok: false, output: '前序未通过，跳过基线快照' }
}
checks.push({
  phase: '基线快照',
  ok: !!(baseline && baseline.ok),
  problems: (baseline && baseline.ok) ? [] : [(baseline && baseline.output) || '基线快照失败或未返回'],
})

const runModels = runLanes && !!(baseline && baseline.ok) && !!(templateReset && templateReset.ok)

let aborted = false
let abortReason = ''

for (const model of models) {
  const mc = []
  modelResults[model.name] = mc

  if (!runModels) {
    mc.push({ phase: model.name + ' 跳过', ok: false, problems: ['前序未通过，跳过 ' + model.name] })
    continue
  }

  if (aborted) {
    mc.push({ phase: model.name + ' 跳过', ok: false, problems: ['已终止后续子workflow（' + abortReason + '），跳过 ' + model.name] })
    continue
  }

  phase('模型 ' + model.name + ' 检查已有归档')

  const existing = forceRerun
    ? { ok: false, problems: ['forceRerun=true，强制重跑，不跳过'] }
    : await agent(
      '只读检查模型 ' + model.name + ' 是否已有完成且成功的归档（不修改任何文件、不提交）。\n' +
      '读取文件 ' + configPath + ' 的 JSON，取 InputDir 与 CodeDeliver 字段（字段名严格为 InputDir / CodeDeliver）。\n' +
      '本次 lane=' + lane + '，只检查需要的端。\n' +
      '对每端 dirs 的每条 dest：目标 = <InputDir> + "/" + （dest 开头 "4-code/" 替换为 "4-code/' + model.dir + '/"）。\n' +
      '判定为「已有成功归档」必须全部满足：\n' +
      '1) 每条 dirs 目标 Test-Path 为 True，(Get-ChildItem 目标 -Recurse -File).Count > 0；\n' +
      '2) 每条 files 目标 Test-Path 为 True，(Get-Item 目标).Length > 0；\n' +
      '3) git -C <InputDir> status --short 输出中该目录下无未提交改动；\n' +
      '4) git -C <InputDir> log -1 --format=%h -- 4-code/' + model.dir + '/ 输出非空（该路径有提交记录）。注意：判定只看该路径自身的提交记录，禁止要求「最近一次提交包含该路径」（其它文件的提交不应影响本判据）。\n' +
      '返回 {ok, problems[]}：ok=true 表示已有成功归档（可跳过本次执行）；problems 列出未满足项（含实测数据）。',
      {
        agentType: 'general',
        model: defaultModel,
        timeoutMs: taskTimeoutMs,
        label: model.name + ' 检查已有归档',
        schema: {
          type: 'object',
          properties: { ok: { type: 'boolean' }, problems: { type: 'array', items: { type: 'string' } } },
          required: ['ok'],
        },
      }
    )

  if (!forceRerun) {
    mc.push({
      phase: model.name + ' 检查已有归档',
      ok: true,
      problems: (existing && existing.ok)
        ? ['已有成功归档：<InputDir>/4-code/' + model.dir + '/，跳过本次执行']
        : ['无已有归档或未通过校验，本次正常执行' + ((existing && existing.problems && existing.problems.length) ? '：' + existing.problems.join('；') : '')],
    })
  }

  if (!forceRerun && existing && existing.ok) {
    mc.push({ phase: model.name + ' 跳过（已有归档）', ok: true, problems: ['复用 <InputDir>/4-code/' + model.dir + '/，未执行子workflow'] })
    continue
  }

  phase('模型 ' + model.name + ' 恢复基线')

  const restored = await agent(
    '读取文件 ' + configPath + ' 的 JSON，取 CodeDeliver 字段（字段名严格为 CodeDeliver）。\n' +
    '本次 lane=' + lane + '，只处理需要的端（lane=server 处理 CodeDeliver.server；lane=client 处理 CodeDeliver.client；lane=both 两端都处理）。\n' +
    '基线目录：xtemp/' + module + '/4-code-baseline。映射：dest 去掉开头的 "4-code/" 即基线内相对路径。\n' +
    '把基线恢复到 code_root（为模型 ' + model.name + ' 准备与基线一致的起点）：\n' +
    '对每端 dirs 逐项处理：\n' +
    '1) 若 <src> 已存在，Remove-Item -LiteralPath <src> -Recurse -Force 删除；\n' +
    '2) <src> 父目录不存在则 New-Item -ItemType Directory -Force 创建；\n' +
    '3) Copy-Item -LiteralPath <基线>/<相对路径> -Destination <src> -Recurse -Force；\n' +
    '4) 用 (Get-ChildItem <src> -Recurse -File).Count 记录条目数。\n' +
    '对每端 files 逐项处理：父目录不存在则创建；Copy-Item -LiteralPath <基线>/<相对路径> -Destination <src> -Force；Test-Path <src> 确认。\n' +
    '若某条基线路径不存在，明确报错并停止，不要静默跳过。\n' +
    '返回 {ok, output}：output 含每条 基线→src 的恢复结果与文件数。',
    {
      agentType: 'general',
      model: defaultModel,
      timeoutMs: taskTimeoutMs,
      label: model.name + ' 恢复基线',
      schema: {
        type: 'object',
        properties: { ok: { type: 'boolean' }, output: { type: 'string' } },
        required: ['ok'],
      },
    }
  )
  mc.push({
    phase: model.name + ' 恢复基线',
    ok: !!(restored && restored.ok),
    problems: (restored && restored.ok) ? [] : [(restored && restored.output) || '恢复基线失败或未返回'],
  })

  if (!(restored && restored.ok)) {
    mc.push({ phase: model.name + ' 子workflow', ok: false, problems: ['恢复基线失败，跳过 ' + model.name + ' 子workflow'] })
    continue
  }

  phase('模型 ' + model.name + ' 子workflow执行')

  const subArgs = {
    module: module,
    lane: lane,
    modelId: model.id,
    modelName: model.name,
    cleanBefore: true,
    identitySynced: true,
    pushArtifacts: false,
  }

  const subResult = await agent(
    '请调用 workflow 工具执行一个子工作流，参数要求：\n' +
    '- scriptPath: "' + subWorkflowPath + '"\n' +
    '- args: ' + JSON.stringify(subArgs) + '\n' +
    '不要传 background，不要传 script（二选一规则）。必须等子工作流真正执行完成。\n' +
    '完成后把 workflow 返回的最终结果 JSON 原样作为你的回复输出，不要添加解释文字，禁止使用 markdown 代码围栏（不要写 ```json / ```）。',
    {
      label: '子workflow:' + model.name,
      agentType: 'general',
      model: defaultModel,
      timeoutMs: subWorkflowTimeoutMs,
    }
  )

  let subData
  if (typeof subResult === 'string') {
    subData = parseJsonLoose(subResult) || { ok: false, raw: subResult }
  } else {
    subData = subResult || { ok: false }
  }

  if (subData && subData.checks) {
    for (const c of subData.checks) {
      mc.push(c)
    }
  } else {
    mc.push({ phase: model.name + ' 子workflow', ok: false, problems: ['子workflow返回异常: ' + (typeof subResult === 'string' ? subResult.slice(0, 200) : JSON.stringify(subData).slice(0, 200))] })
  }

  const valveOk = !!(subData && subData.ok)

  phase('模型 ' + model.name + ' 归档产物')
  let archived
  archived = await agent(
    '读取文件 ' + configPath + ' 的 JSON，取 InputDir 与 CodeDeliver 字段（字段名严格为 InputDir / CodeDeliver）。\n' +
    '子workflow 自身判定 ok=' + (valveOk ? 'true' : 'false') + '（本步无条件归档，不因它失败而跳过）。\n' +
    '注意：4-code 阶段的代码产物写在 CodeDeliver 的 src（xcodeDev 工程路径），不在 xtemp/' + module + '/4-code（那里只有 .orchestration 日志），禁止从该目录取产物。\n' +
    'CodeDeliver 结构：{ "server": { "dirs": [{src,dest}], "files": [{src,dest}] }, "client": { "dirs": [{src,dest}], "files": [{src,dest}] } }。\n' +
    'src 支持绝对路径或相对仓库根（当前工作目录）路径；dest 一律相对 InputDir（形如 4-code/server/src/game_scmj）。\n' +
    '本次 lane=' + lane + '，只处理需要的端（lane=server 处理 CodeDeliver.server；lane=client 处理 CodeDeliver.client；lane=both 两端都处理）。\n' +
    '归档目标：把每条 dest 开头的 "4-code/" 替换为 "4-code/' + model.dir + '/"，即 <InputDir>/4-code/' + model.dir + '/server/src/game_scmj 等；该模型的产物独立放在 4-code/' + model.dir + '/ 下（目录名用完整模型名，不用 ' + model.name + '）。\n' +
    '对每端 dirs 逐项处理：\n' +
    '1) 若目标已存在，Remove-Item -LiteralPath <目标> -Recurse -Force 删除；\n' +
    '2) 若目标父目录不存在，New-Item -ItemType Directory -Force 创建；\n' +
    '3) Copy-Item -LiteralPath <src> -Destination <目标> -Recurse -Force 整体复制；\n' +
    '4) 用 Get-ChildItem <目标> 列顶层条目确认。\n' +
    '对每端 files 逐项处理：父目录不存在则创建；Copy-Item -LiteralPath <src> -Destination <目标> -Force；Test-Path <目标> 确认。\n' +
    '若 CodeDeliver 缺失或某端无 dirs/files，明确说明并跳过；若某个 src 不存在，如实报告该条失败，不要伪造复制结果。\n' +
    '然后在 <InputDir> 执行 git 提交并推送：\n' +
    'a) git -C <InputDir> add -A；\n' +
    'b) 用 PowerShell $t=(Get-Date).ToString("yyyy-MM-dd HH:mm:ss") 取北京时间（UTC+8）；若系统时区非 UTC+8，用 [System.TimeZoneInfo]::ConvertTimeBySystemTimeZoneId 转到 China Standard Time；\n' +
    'c) git -C <InputDir> commit -m "4-code 模型对比 ' + model.name + ' 产物提交 $t module=' + module + ' lane=' + lane + '"；若输出含 "nothing to commit" 表示无差异，视为成功并跳过 d)；\n' +
    'd) git -C <InputDir> push；\n' +
    '返回 {ok, output}：ok=至少有一条 src 成功复制；output 含每条 src→目标 的复制结果与条目数、git 输出摘要。',
    {
      agentType: 'general',
      model: defaultModel,
      timeoutMs: taskTimeoutMs,
      label: model.name + ' 归档产物',
      schema: {
        type: 'object',
        properties: { ok: { type: 'boolean' }, output: { type: 'string' } },
        required: ['ok'],
      },
    }
  )
  mc.push({
    phase: model.name + ' 归档产物',
    ok: !!(archived && archived.ok),
    problems: (archived && archived.ok) ? [] : [(archived && archived.output) || '归档失败或未执行'],
  })

  phase('模型 ' + model.name + ' 校验归档')

  const verified = await agent(
    '只读校验模型 ' + model.name + ' 的归档是否成功（不修改任何文件、不提交）。\n' +
    '读取文件 ' + configPath + ' 的 JSON，取 InputDir 与 CodeDeliver 字段（字段名严格为 InputDir / CodeDeliver）。\n' +
    '本次 lane=' + lane + '，只校验需要的端。\n' +
    '对每端 dirs 的每条 dest：目标 = <InputDir> + "/" + （dest 开头 "4-code/" 替换为 "4-code/' + model.dir + '/"）。\n' +
    '1) Test-Path 目标 必须为 True；\n' +
    '2) (Get-ChildItem 目标 -Recurse -File).Count 必须 > 0，并与 <src> 当前文件数比对：少于 <src> 文件数的 80% 记为不通过；\n' +
    '3) 对每端 files 的每条 dest：目标 Test-Path 必须为 True，(Get-Item 目标).Length 必须 > 0。\n' +
    '4) 用 git -C <InputDir> status --short 检查：输出中不得出现 4-code/' + model.dir + '/ 下的未提交改动；\n' +
    '5) 用 git -C <InputDir> log -1 --format=%h -- 4-code/' + model.dir + '/ 确认输出非空（该路径有提交记录）；禁止要求「最近一次提交包含该路径」；\n' +
    '返回 {ok, problems[]}：ok=上述全部通过；problems 逐条列出不通过项，含实测数据（目标文件数 / src 文件数、缺失路径）。',
    {
      agentType: 'general',
      model: defaultModel,
      timeoutMs: taskTimeoutMs,
      label: model.name + ' 校验归档',
      schema: {
        type: 'object',
        properties: { ok: { type: 'boolean' }, problems: { type: 'array', items: { type: 'string' } } },
        required: ['ok'],
      },
    }
  )
  mc.push({
    phase: model.name + ' 校验归档',
    ok: !!(verified && verified.ok),
    problems: (verified && verified.problems) || (verified ? [] : ['校验归档 agent 未返回结果']),
  })

  if (!(archived && archived.ok) || !(verified && verified.ok)) {
    aborted = true
    abortReason = model.name + ' 归档未通过校验'
  }
}

phase('生成对比报告')

const report = await agent(
  '生成 4-code 多模型生成效果对比报告。\n' +
  '\n' +
  '=== 步骤 1：读取配置 ===\n' +
  '读取文件 ' + configPath + ' 的 JSON，取 InputDir 字段（字段名严格为 InputDir）。\n' +
  '报告路径：<InputDir>/4-code/model-comparison-report.md（目录不存在则先 New-Item -ItemType Directory -Force 创建）。\n' +
  '\n' +
  '=== 步骤 2：读取执行元数据（多个 runs 文件） ===\n' +
  '本次 workflow 采用父子嵌套执行（父workflow + 3个子workflow），每个 workflow 各自有独立的 runs 文件。\n' +
  '需要合并读取所有相关的 runs 文件才能获取完整的 agent 耗时和 token 数据。\n' +
  '\n' +
  '在 .opencode-workflows/runs/ 目录下找到最近修改的 runs 文件（取最近 10 个）：\n' +
  '  $files = Get-ChildItem -LiteralPath .opencode-workflows/runs -Filter *.json | Sort-Object LastWriteTime -Descending | Select-Object -First 10\n' +
  '对每个文件读取 JSON（Get-Content -Raw | ConvertFrom-Json），取 agents 数组。\n' +
  '每个 agent 含以下字段：\n' +
  '  - label：显示名（如 "deepseek server 1-code-data-skill"、"deepseek 清理旧产物"、"子workflow:deepseek"、"闸门" 等）\n' +
  '  - phase：阶段名\n' +
  '  - status：状态（ok / failed）\n' +
  '  - durationMs：耗时毫秒\n' +
  '  - tokens：总 token\n' +
  '  - inputTokens：输入 token\n' +
  '  - outputTokens：输出 token\n' +
  '  - model：模型 ID\n' +
  '  - cost：成本\n' +
  '\n' +
  '合并所有文件的 agents 数组为一个列表。去重规则：按 id 字段去重（每个 agent 有唯一 id 如 "run-xxx:N"），避免同一 agent 被多次读取。\n' +
  '\n' +
  '=== 步骤 3：分组和汇总 ===\n' +
  '参与对比的模型：' + models.map(m => m.name).join(' / ') + '\n' +
  '对合并后的 agents 列表，按 label 前缀分组：\n' +
  '  - label 以 "deepseek " 开头 → 归入 deepseek 模型组（子workflow内部的 skill agent）\n' +
  '  - label 以 "gpt " 开头 → 归入 gpt 模型组\n' +
  '  - label 以 "claude " 开头 → 归入 claude 模型组\n' +
  '  - label 以 "子workflow:deepseek" 开头 → 归入 deepseek 模型组（父workflow中调用子workflow的 agent，代表该模型子workflow的总执行时间）\n' +
  '  - label 以 "子workflow:gpt" 开头 → 归入 gpt 模型组\n' +
  '  - label 以 "子workflow:claude" 开头 → 归入 claude 模型组\n' +
  '  - 其余（闸门/同步前序产物/脚手架补齐/生成对比报告/git 提交报告等）→ 归入"公共"组，不计入模型对比\n' +
  '\n' +
  '对每个模型组计算：\n' +
  '  - 子workflow总耗时：label 为 "子workflow:模型名" 的 agent 的 durationMs（这是父workflow中等待子workflow完成的总时间，包含子workflow内部所有 agent 的执行时间）\n' +
  '  - 各 skill 明细耗时：子workflow内部各 agent（label 以 "模型名 server/client" 开头）的 durationMs\n' +
  '  - 各 skill 明细 token：同上 agent 的 tokens / inputTokens / outputTokens\n' +
  '  - 模型组总 token = sum(该组所有 agent 的 tokens)\n' +
  '  - 模型组总输入 token = sum(inputTokens)\n' +
  '  - 模型组总输出 token = sum(outputTokens)\n' +
  '  - 各阶段耗时：按 phase 分组 sum(durationMs)\n' +
  '\n' +
  '=== 步骤 4：结合检查结果 ===\n' +
  '各模型检查结果 JSON（来自父workflow运行时记录）：\n' + JSON.stringify(modelResults, null, 2) + '\n' +
  '将其中的 ok/problems 信息与 runs 文件中的 status/durationMs/tokens 合并，确保报告同时包含通过状态和耗时/token 数据。\n' +
  '\n' +
  '=== 步骤 5：生成报告 ===\n' +
  '模块 module=' + module + '，lane=' + lane + '\n' +
  '报告内容要求（全部用中文）：\n' +
  '\n' +
  '1) 标题：4-code 多模型生成效果对比报告\n' +
  '2) 生成时间：用 PowerShell (Get-Date).ToString("yyyy-MM-dd HH:mm:ss") 取当前时间（应为北京时间 UTC+8）；若系统时区非 UTC+8，用 [System.TimeZoneInfo]::ConvertTimeBySystemTimeZoneId 转到 China Standard Time\n' +
  '3) 基本信息：module、lane、参与对比的模型列表（每个模型标注 显示名 / 完整模型Id / 产物目录 <InputDir>/4-code/<产物目录名>）、子workflow路径\n' +
  '   模型与产物目录对照：\n' +
  models.map(m => '   - ' + m.name + '：id=' + m.id + '，产物目录=<InputDir>/4-code/' + m.dir + '/').join('\n') + '\n' +
  '\n' +
  '4) 模型概览表（markdown 表格）：\n' +
  '   | 模型 | 子workflow总耗时 | skill总耗时 | 总Token | 输入Token | 输出Token | 通过阶段数 | 失败阶段数 | 是否全部通过 |\n' +
  '   - 子workflow总耗时：label 为 "子workflow:模型名" 的 agent 的 durationMs\n' +
  '   - skill总耗时：该模型组所有 skill agent 的 durationMs 之和\n' +
  '   - 耗时同时显示毫秒和可读格式（如 "662177ms (11分02秒)"）\n' +
  '\n' +
  '5) 各模型各任务详细耗时表（markdown 表格）：\n' +
  '   | 模型 | 任务名(label) | 阶段(phase) | 状态 | 耗时(ms) | 耗时(可读) | 输入Token | 输出Token | 总Token |\n' +
  '   按模型分组，组内按 label 排序\n' +
  '\n' +
  '6) 各模型各阶段汇总表（markdown 表格）：\n' +
  '   | 模型 | 阶段 | 任务数 | 总耗时(ms) | 总耗时(可读) | 总Token |\n' +
  '   按 phase 分组汇总\n' +
  '\n' +
  '7) 各模型各端（server/client）汇总表：\n' +
  '   | 模型 | 端 | 任务数 | 总耗时 | 总Token | 是否全部通过 |\n' +
  '\n' +
  '8) 对比分析：\n' +
  '   - 耗时对比：哪个模型最快，哪个最慢，差距多少\n' +
  '   - Token 消耗对比：哪个模型消耗最少，哪个最多，差距多少\n' +
  '   - 通过率对比：各模型 server 端和 client 端的通过情况\n' +
  '   - 效率排名：综合耗时和 token，按性价比排序\n' +
  '\n' +
  '9) 问题清单：\n' +
  '   按模型分组，列出每个失败阶段的问题\n' +
  '\n' +
  '10) 总结和建议：\n' +
  '   - 哪个模型全部通过\n' +
  '   - 哪个模型有失败\n' +
  '   - 综合耗时、token、通过率，建议选用哪个模型\n' +
  '\n' +
  '将报告写入 <InputDir>/4-code/model-comparison-report.md。\n' +
  '返回 {path, ok}。',
  {
    agentType: 'general',
    model: defaultModel,
    timeoutMs: taskTimeoutMs,
    label: '生成对比报告',
    schema: {
      type: 'object',
      properties: { path: { type: 'string' }, ok: { type: 'boolean' } },
      required: ['path'],
    },
  }
)
checks.push({
  phase: '生成对比报告',
  ok: !!(report && report.ok),
  problems: (report && report.ok) ? [] : ['报告生成失败或未执行'],
})

phase('git 提交报告')
let pushed
if (report && report.ok) {
  pushed = await agent(
    '读取文件 ' + configPath + ' 的 JSON，取 InputDir 字段（字段名严格为 InputDir）。\n' +
    '在 <InputDir> 执行 git 提交并推送对比报告：\n' +
    'a) git -C <InputDir> add -A；\n' +
    'b) 用 PowerShell $t=(Get-Date).ToString("yyyy-MM-dd HH:mm:ss") 取北京时间（UTC+8）；若系统时区非 UTC+8，用 [System.TimeZoneInfo]::ConvertTimeBySystemTimeZoneId 转到 China Standard Time；\n' +
    'c) git -C <InputDir> commit -m "4-code 多模型对比报告 $t module=' + module + ' lane=' + lane + '"；\n' +
    'd) git -C <InputDir> push；\n' +
    '返回 {ok, output}。',
    {
      agentType: 'general',
      model: defaultModel,
      timeoutMs: taskTimeoutMs,
      label: 'git 提交报告',
      schema: {
        type: 'object',
        properties: { ok: { type: 'boolean' }, output: { type: 'string' } },
        required: ['ok'],
      },
    }
  )
} else {
  pushed = { ok: false, output: '报告生成失败，跳过 git 提交' }
}
checks.push({
  phase: 'git 提交报告',
  ok: !!(pushed && pushed.ok),
  problems: (pushed && pushed.ok) ? [] : [(pushed && pushed.output) || 'git 提交失败或未执行'],
})

return {
  module: module,
  lane: lane,
  models: models.map(m => m.name),
  modelResults: modelResults,
  report: report,
  pushed: pushed,
  checks: checks,
}
